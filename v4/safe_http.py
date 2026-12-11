from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError

HOSTS = frozenset(("api.bitget.com","api.dexscreener.com","fapi.binance.com","www.coindesk.com","www.okx.com"))

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(req.full_url, code, "Redirect blocked", headers, fp)

def urlopen(url, timeout=10):
    req = url if isinstance(url, Request) else Request(url)
    parts = urlsplit(req.full_url)
    if (parts.scheme != "https" or parts.hostname not in HOSTS
        or parts.username is not None or parts.password is not None
        or parts.port not in (None,443) or req.get_method() != "GET"):
        raise ValueError("Unapproved public data request")
    return build_opener(NoRedirect()).open(req, timeout=timeout)
