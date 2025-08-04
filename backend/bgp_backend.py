import asyncio
import json
from typing import Dict, Set, Tuple, Optional

from fastapi import FastAPI, Query, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import websockets

app = FastAPI()

# Data structure: store[prefix]["live"] = set of (host, as_path_tuple)
store: Dict[str, Dict[str, Set[Tuple[str, Tuple[int, ...]]]]] = {}

# Keep track of running listener tasks
listener_tasks: Dict[str, asyncio.Task] = {}

# Request body model for POST
class PrefixRequest(BaseModel):
    prefix: str


async def ris_listener(prefix: str):
    uri = "wss://ris-live.ripe.net/v1/ws/"
    print(f"[RIS LISTENER] Connecting to RIS Live for prefix: {prefix} ...")
    try:
        async with websockets.connect(uri) as ws:
            subscribe_msg = {
                "type": "ris_subscribe",
                "data": {
                    "prefix": prefix,
                    "type": "UPDATE",
                    "require": "announcements"
                }
            }
            await ws.send(json.dumps(subscribe_msg))
            print(f"[RIS LISTENER] Subscription sent for prefix {prefix}")

            async for message in ws:
                print(f"[RIS LISTENER] Raw message received (truncated): {message[:300]}")
                data = json.loads(message)
                msg_type = data.get("type")
                print(f"[RIS LISTENER] Message type: {msg_type}")

                if msg_type == "ris_message":
                    announcement_data = data.get("data", {})
                    path = announcement_data.get("path")
                    host = announcement_data.get("host", "unknown")

                    if path:
                        print(f"[RIS LISTENER] AS Path received from {host}: {path}")

                        store.setdefault(prefix, {}).setdefault("live", set())
                        key = (host, tuple(path))

                        if key not in store[prefix]["live"]:
                            store[prefix]["live"].add(key)
                            print(f"[RIS LISTENER] New AS Path added for prefix {prefix} from {host}")
                        else:
                            print(f"[RIS LISTENER] Duplicate AS Path ignored for prefix {prefix} from {host}")
                    else:
                        print(f"[RIS LISTENER] No AS Path found in message.")
                else:
                    print(f"[RIS LISTENER] Ignored message type: {msg_type}")
    except Exception as e:
        print(f"[RIS LISTENER] WebSocket error for prefix {prefix}: {e}")


@app.api_route("/start", methods=["GET", "POST"])
async def start_live_collection(
    request: Request,
    prefix: Optional[str] = Query(None, description="Prefix to subscribe to, e.g., 1.1.1.0/24"),
    body: Optional[PrefixRequest] = None
):
    # Use prefix from query or JSON body
    prefix = prefix or (body.prefix if body else None)

    if not prefix:
        raise HTTPException(status_code=400, detail="Missing 'prefix' in query or JSON")

    if prefix in listener_tasks:
        return {"status": "already_subscribed", "prefix": prefix}

    task = asyncio.create_task(ris_listener(prefix))
    listener_tasks[prefix] = task
    print(f"[API] Started RIS listener task for prefix: {prefix}")
    return {"status": "subscribed", "prefix": prefix}


@app.get("/paths")
async def get_paths(prefix: str = Query(..., description="Prefix to query AS paths for")):
    print(f"[API] Fetching AS paths for prefix: {prefix}")

    paths = store.get(prefix, {}).get("live", set())
    if not paths:
        print(f"[API] No AS paths found for prefix {prefix}")
        return JSONResponse(content={"paths": [], "message": "No paths found"})

    path_list = [{"host": host, "as_path": list(as_path)} for host, as_path in paths]

    print(f"[API] Returning {len(path_list)} paths for prefix {prefix}")
    return {"paths": path_list}


@app.on_event("shutdown")
async def shutdown_event():
    print("[API] Shutting down RIS listeners...")
    for prefix, task in listener_tasks.items():
        task.cancel()
    await asyncio.gather(*listener_tasks.values(), return_exceptions=True)
    print("[API] All RIS listener tasks cancelled.")
