"""Minimal JSON-RPC client (standard library). Tries the chain's `rpc`, then each `rpc_fallback`; the transport is
injectable so tests run offline. Every request carries config `user_agent` (public RPCs refuse Python's default)."""

import json
import urllib.error
import urllib.request


class RpcError(Exception):
    """The node answered with an error object."""


class Unavailable(OSError):
    """No endpoint served the request."""


def http_post(url, body, user_agent, timeout):
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json", "User-Agent": user_agent})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


class Client:
    def __init__(self, urls, user_agent, timeout=20, post=None):
        self.urls, self.user_agent, self.timeout = list(urls), user_agent, timeout
        self._post = post or http_post
        self._id = 0

    def call(self, method, params=None):
        self._id += 1
        body = json.dumps({"jsonrpc": "2.0", "id": self._id, "method": method, "params": params or []}).encode()
        errors = []
        for i, url in enumerate(self.urls):
            try:
                reply = json.loads(self._post(url, body, self.user_agent, self.timeout))
            except (OSError, urllib.error.URLError, ValueError) as e:
                errors.append(f"{url}: {e}")
                continue
            if "error" in reply:
                raise RpcError(f"{method}: {reply['error']}")
            if i:  # the endpoint that answered goes first for the rest of this run
                self.urls.insert(0, self.urls.pop(i))
            return reply["result"]
        raise Unavailable(f"{method}: " + "; ".join(errors))


def for_chain(chain, rpc, user_agent, post=None):
    return Client([rpc, *chain.get("rpc_fallback", [])], user_agent, post=post)
