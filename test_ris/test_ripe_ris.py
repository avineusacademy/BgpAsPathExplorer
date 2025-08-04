import asyncio
import websockets
import json

async def test_ripe_ris():
    uri = "wss://ris-live.ripe.net/v1/ws/"
    try:
        async with websockets.connect(uri) as ws:
            subscribe_msg = {
                "type": "ris_subscribe",
                "data": {
                    "prefix": "1.1.1.0/24",
                    "type": "UPDATE",
                    "require": "announcements"
                }
            }
            await ws.send(json.dumps(subscribe_msg))
            print("Subscribed to prefix 1.1.1.0/24")

            for _ in range(5):
                message = await ws.recv()
                print("Received message:", message)
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    asyncio.run(test_ripe_ris())
