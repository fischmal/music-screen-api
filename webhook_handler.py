"""Helper class to handle webhook callbacks from node-sonos-http-api and various REST commands."""
import copy

import logging
import performance as perf
import functools
from aiohttp import web

def strtobool(val):
    val = str(val).strip().lower()
    if val in ("y", "yes", "t", "true", "on", "1"):
        return 1
    if val in ("n", "no", "f", "false", "off", "0"):
        return 0
    raise ValueError(f"invalid truth value {val!r}")

def brief_error_log(handler_func):
    @functools.wraps(handler_func)
    async def wrapper(*args, **kwargs):
        try:
            return await handler_func(*args, **kwargs)
        except Exception as e:
            logging.exception("Unhandled exception in webhook handler")
            return web.Response(status=500, text="Internal Server Error")
    return wrapper


class SonosWebhook:
    def __init__(self, display, sonos_data, callback):
        """Initialize the webhook handler."""
        self.callback = callback
        self.display = display
        self.runner = None
        self.sonos_data = sonos_data

    async def listen(self):
        """Start listening server."""
        app = web.Application()
        app.add_routes(
            [
                web.post("/", self.handle_webhook),
                web.get("/status", self.get_status),
                web.post("/set-room", self.set_room),
                web.post("/show-detail", self.show_detail),
            ]
        )
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 8080)
        await site.start()

    @brief_error_log
    async def get_status(self, request):
        """Report the status of the application."""
        payload = copy.copy(vars(self.sonos_data))
        payload.pop("session")
        payload.pop("stations", None)
        payload.pop("_event_track", None)
        payload["poll_interval_s"] = self.sonos_data.poll_interval
        return web.json_response(payload)

    @brief_error_log
    async def set_room(self, request):
        """Set the monitored room."""
        payload = await request.post()
        try:
            room, = payload.getall("room", [])
            self.sonos_data.set_room(room)
        except ValueError:
            return web.Response(status=400, text="Provide one valid room name")
        return web.Response(text="OK")

    @brief_error_log
    async def show_detail(self, request):
        """Set the monitored room."""
        if not self.sonos_data.is_playing():
            return web.HTTPBadRequest(reason="Not playing")

        payload = await request.post()
        detail = payload.get("detail")
        if not detail:
            return web.HTTPBadRequest(reason="Parameter 'detail' must be provided")

        detail = strtobool(detail)
        timeout = payload.get("timeout")
        if timeout:
            timeout = int(timeout)
        self.display.show_album(detail, timeout)
        return web.Response(text="OK")

    @brief_error_log
    async def handle_webhook(self, request):
        """Handle a webhook received from node-sonos-http-api."""
        try:
            event = await request.json()
        except ValueError:
            return web.Response(status=400, text="Invalid JSON")
        if not isinstance(event, dict) or not isinstance(event.get("type"), str):
            return web.Response(status=400, text="Missing event type")
        if event["type"] == "transport-state":
            data = event.get("data")
            if not isinstance(data, dict) or not isinstance(data.get("roomName"), str):
                return web.Response(status=400, text="Missing room")
            if data["roomName"] == self.sonos_data.room:
                state = data.get("state")
                if not isinstance(state, dict):
                    return web.Response(status=400, text="Missing state")
                with perf.measure("webhook"):
                    with perf.stage("metadata_ms"):
                        if not await self.sonos_data.refresh(state):
                            return web.Response(status=400, text="Invalid state")
                    await self.callback()
        return web.Response(text="OK")

    async def stop(self):
        """Stop the listening server."""
        if self.runner:
            await self.runner.cleanup()
