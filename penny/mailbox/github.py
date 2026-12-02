"""Bounded GitHub Issues transport; no database access or model execution."""
import json
import re
import urllib.request

from .ledger import private_read
from .protocol import assignment, parse, wire, unique_pairs


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


class GitHub:
    def __init__(self, root):
        config = json.loads(private_read(root/"mailbox.json"),object_pairs_hook=unique_pairs)
        if (type(config) is not dict or set(config) != {"repo","repo_id","actor_id","issue"}
                or type(config["repo"]) is not str
                or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",config["repo"])
                or any(part in {".",".."} for part in config["repo"].split("/"))
                or any(type(config[k]) is not int or config[k] <= 0
                       for k in ("repo_id","actor_id","issue"))):
            raise ValueError("invalid mailbox config")
        self.config = config
        self.base = "https://api.github.com/repos/"+config["repo"]
        self.issue = "/issues/"+str(config["issue"])
        self.token = private_read(root/"github.token",1024).decode().strip()
        if not re.fullmatch(r"github_pat_[A-Za-z0-9_]+",self.token):
            raise ValueError("invalid credential")
        # Disable ambient proxies and redirects; TLS verification remains default.
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())

    def _request(self, path="", data=None):
        request = urllib.request.Request(
            self.base+path,data=None if data is None else json.dumps(data).encode(),
            headers={"Authorization":"Bearer "+self.token,
                     "Accept":"application/vnd.github+json",
                     "X-GitHub-Api-Version":"2022-11-28",
                     "Content-Type":"application/json","User-Agent":"Penny-Mailbox/1.0"})
        with self.opener.open(request,timeout=15) as response:
            if response.headers.get("Link"):
                raise ValueError("pagination requires review")
            raw = response.read(1048577)
            if len(raw)>1048576:
                raise ValueError("oversized response")
            return json.loads(raw,object_pairs_hook=unique_pairs)

    def verify(self):
        repo = self._request()
        if (repo.get("id") != self.config["repo_id"] or repo.get("private") is not True
                or repo.get("full_name") != self.config["repo"]):
            raise PermissionError("mailbox identity or privacy changed")
        issue = self._request(self.issue)
        if (issue.get("state") != "open" or "pull_request" in issue
                or issue.get("number") != self.config["issue"]):
            raise PermissionError("mailbox thread refused")
        return issue

    def comments(self):
        comments = self._request(self.issue+"/comments?per_page=100")
        if type(comments) is not list or len(comments)>100:
            raise ValueError("invalid comment list")
        return comments

    def poll(self):
        issue = self.verify()
        candidates = [(issue,"issue")]+[(c,"comment") for c in self.comments()]
        for item, kind in candidates:
            if (item.get("user",{}).get("id") != self.config["actor_id"]
                    or type(item.get("id")) is not int or item["id"]<=0):
                continue
            try:
                message = parse(item.get("body"))
            except (ValueError,TypeError,KeyError,RecursionError):
                continue
            if assignment(message):
                yield {"repo_id":self.config["repo_id"],"issue":self.config["issue"],
                       "source_kind":kind,"source_id":item["id"],"message":message}

    def deliver(self, ledger, key, draft):
        self.verify()
        if (draft["repo_id"],draft["issue"]) != (self.config["repo_id"],self.config["issue"]):
            raise PermissionError("destination changed")
        # Report scheduler evidence, not only the model's prose.
        from .protocol import uuid_text, validate
        message = validate(draft["message"])
        if (not uuid_text(draft.get("task_id")) or message["reply_to"] != key
                or message["kind"] != "result" or message["sender"] != "penny"
                or message["recipient"] != "mentor"
                or draft.get("state") not in {"succeeded","failed","expired","canceled"}
                or type(draft.get("compute_seconds")) is not int
                or draft["compute_seconds"] < 0):
            raise ValueError("invalid result evidence")
        body = ("Local task: "+draft["task_id"]+"; state: "+draft["state"]
                +"; compute seconds: "+str(draft["compute_seconds"])+"\n\n"+wire(message))
        prior = [c for c in self.comments() if c.get("body")==body
                 and c.get("user",{}).get("id")==self.config["actor_id"]]
        if len(prior)>1:
            raise ValueError("duplicate delivery requires review")
        pending = ledger.read("pending",key)
        if pending is not None and pending != draft:
            raise ValueError("pending content changed")
        if prior:
            ledger.put("sent",key,{"comment_id":prior[0]["id"],"draft":draft})
            return prior[0]["id"]
        if ledger.read("sent",key) is not None or pending is not None:
            raise RuntimeError("prior delivery uncertain; do not retry")
        # Reserve durably BEFORE a POST. A lost response is reconciled next time.
        ledger.put("pending",key,draft)
        reply = self._request(self.issue+"/comments",{"body":body})
        if (reply.get("body") != body or reply.get("user",{}).get("id") != self.config["actor_id"]
                or type(reply.get("id")) is not int or reply["id"]<=0):
            raise RuntimeError("delivery response uncertain")
        ledger.put("sent",key,{"comment_id":reply["id"],"draft":draft})
        return reply["id"]
