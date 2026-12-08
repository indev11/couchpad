"""OBS Studio through its built-in WebSocket server (obs-websocket 5, Tools menu in OBS), on this computer only.

The password stays on the PC; phones only see scene names and whether recording or streaming is on.
"""
import asyncio
import base64
import hashlib
import json

import aiohttp

TIMEOUT = 3.0
ACTIONS = {"scene": "SetCurrentProgramScene", "record": "ToggleRecord", "stream": "ToggleStream"}


class ObsError(Exception):
    """str() is shown on the phone."""


def auth_string(password: str, salt: str, challenge: str) -> str:
    secret = base64.b64encode(hashlib.sha256((password + salt).encode()).digest()).decode()
    return base64.b64encode(hashlib.sha256((secret + challenge).encode()).digest()).decode()


class Obs:
    def __init__(self, cfg, host: str = "127.0.0.1"):
        self.cfg, self.host = cfg, host

    async def _run(self, requests: list[tuple[str, dict]]) -> list[dict]:
        # ponytail: one connection per call; keep it open and subscribe to events if polling ever feels slow.
        try:
            return await asyncio.wait_for(self._talk(requests), TIMEOUT)
        except ObsError:
            raise
        except (OSError, aiohttp.ClientError, asyncio.TimeoutError):
            raise ObsError("OBS is not answering. Open it and turn on Tools, WebSocket Server Settings.") from None
        except (KeyError, TypeError, ValueError):
            raise ObsError("OBS sent something unexpected.") from None

    async def _talk(self, requests):
        async with aiohttp.ClientSession() as session, session.ws_connect(f"ws://{self.host}:{self.cfg.obs_port}") as ws:
            async def receive(op):
                msg = await ws.receive()
                if msg.type != aiohttp.WSMsgType.TEXT:
                    if ws.close_code == 4009:
                        raise ObsError("OBS refused the password. Enter it again in Couchpad on the PC.")
                    raise OSError("closed")
                data = json.loads(msg.data)
                return data["d"] if data["op"] == op else await receive(op)

            hello = await receive(0)
            identify = {"rpcVersion": 1, "eventSubscriptions": 0}
            if auth := hello.get("authentication"):
                identify["authentication"] = auth_string(self.cfg.obs_password, auth["salt"], auth["challenge"])
            await ws.send_json({"op": 1, "d": identify})
            await receive(2)
            out = []
            for i, (kind, data) in enumerate(requests):
                await ws.send_json({"op": 6, "d": {"requestType": kind, "requestId": str(i), "requestData": data}})
                reply = await receive(7)
                if not reply["requestStatus"]["result"]:
                    raise ObsError(reply["requestStatus"].get("comment") or "OBS could not do that.")
                out.append(reply.get("responseData") or {})
            return out

    async def status(self) -> dict:
        scenes, record, stream = await self._run([("GetSceneList", {}), ("GetRecordStatus", {}), ("GetStreamStatus", {})])
        clock = lambda s: s["outputTimecode"].split(".")[0] if s.get("outputActive") else None
        return {"scene": scenes["currentProgramSceneName"],
                "scenes": [s["sceneName"] for s in reversed(scenes["scenes"])],  # OBS lists bottom first
                "record": clock(record), "stream": clock(stream)}

    async def act(self, action: str, scene: str | None = None) -> None:
        if action not in ACTIONS or (action == "scene" and not isinstance(scene, str)):
            raise ObsError("Unknown action.")
        await self._run([(ACTIONS[action], {"sceneName": scene} if action == "scene" else {})])
