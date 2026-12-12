"""Nexus Mods lookups through the public v2 GraphQL API.

Search, mod details (with requirements) and file lists need no API key. If
NEXUS_API_KEY is set it is sent anyway, which raises the rate limits.

Downloads are not done here: without Premium, Nexus only hands out download
links through its website, so `open_download_page` opens the file's
"Mod Manager Download" page for the user to click.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
import webbrowser
from typing import Any

from . import __version__

GRAPHQL_URL = "https://api.nexusmods.com/v2/graphql"
SITE = "https://www.nexusmods.com"
DEFAULT_DOMAIN = "skyrimspecialedition"

# Most useful first; the rest are hidden unless asked for.
FILE_CATEGORY_ORDER = ["MAIN", "UPDATE", "OPTIONAL", "MISCELLANEOUS", "OLD_VERSION", "ARCHIVED", "DELETED"]
CURRENT_CATEGORIES = {"MAIN", "UPDATE", "OPTIONAL", "MISCELLANEOUS"}


class NexusError(Exception):
    pass


def _post(query: str, variables: dict[str, Any] | None = None, timeout: float = 30) -> dict[str, Any]:
    body = json.dumps({"query": query, "variables": variables or {}}).encode("utf-8")
    headers = {
        "Content-Type": "application/json",
        "User-Agent": f"mo2cli/{__version__}",
        "Application-Name": "mo2cli",
        "Application-Version": __version__,
    }
    key = os.environ.get("NEXUS_API_KEY")
    if key:
        headers["apikey"] = key
    req = urllib.request.Request(GRAPHQL_URL, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise NexusError(f"Nexus API HTTP {exc.code}: {exc.read()[:300]!r}") from exc
    except urllib.error.URLError as exc:
        raise NexusError(f"could not reach Nexus: {exc.reason}") from exc
    if data.get("errors"):
        raise NexusError("Nexus API error: " + "; ".join(e.get("message", "?") for e in data["errors"]))
    return data.get("data") or {}


_game_ids: dict[str, int] = {"skyrimspecialedition": 1704, "skyrim": 110}


def game_id(domain: str) -> int:
    if domain in _game_ids:
        return _game_ids[domain]
    data = _post("query($d: String!){ game(domainName: $d){ id } }", {"d": domain})
    game = data.get("game")
    if not game:
        raise NexusError(f"unknown Nexus game domain '{domain}'")
    _game_ids[domain] = int(game["id"])
    return _game_ids[domain]


def mod_url(domain: str, mod_id: int) -> str:
    return f"{SITE}/{domain}/mods/{mod_id}"


def download_page_url(domain: str, mod_id: int, file_id: int | None = None) -> str:
    if file_id:
        return f"{mod_url(domain, mod_id)}?tab=files&file_id={file_id}&nmm=1"
    return f"{mod_url(domain, mod_id)}?tab=files"


SEARCH_QUERY = """
query($f: ModsFilter, $s: [ModsSort!], $n: Int){
  mods(filter: $f, sort: $s, count: $n){
    totalCount
    nodes { modId name summary author version endorsements downloads updatedAt adultContent }
  }
}"""


def search(query: str, domain: str = DEFAULT_DOMAIN, count: int = 10, adult: bool = False) -> dict[str, Any]:
    flt: dict[str, Any] = {
        "gameDomainName": [{"value": domain, "op": "EQUALS"}],
        "name": [{"value": query, "op": "WILDCARD"}],
    }
    if not adult:
        flt["adultContent"] = [{"value": False, "op": "EQUALS"}]
    data = _post(SEARCH_QUERY, {"f": flt, "s": [{"endorsements": {"direction": "DESC"}}], "n": count})
    mods = data.get("mods") or {}
    nodes = mods.get("nodes") or []
    for n in nodes:
        n["url"] = mod_url(domain, n["modId"])
    return {"total": mods.get("totalCount", len(nodes)), "domain": domain, "mods": nodes}


MOD_QUERY = """
query($ids: [CompositeIdInput!]!){
  legacyMods(ids: $ids){
    nodes {
      modId name summary description version author category endorsements downloads
      updatedAt createdAt status adultContent
      uploader { name }
      modRequirements {
        nexusRequirements { nodes { modId modName notes url gameId externalRequirement } }
        dlcRequirements { gameExpansion { name } }
      }
    }
  }
}"""


def bbcode_to_text(text: str) -> str:
    text = re.sub(r"<br\s*/?>", "\n", text or "", flags=re.I)
    text = re.sub(r"\[/\*\]", "\n", text)
    text = re.sub(r"\[\*\]", "- ", text)
    text = re.sub(r"\[url=([^\]]+)\](.*?)\[/url\]", r"\2 (\1)", text, flags=re.I | re.S)
    text = re.sub(r"\[img\].*?\[/img\]", "", text, flags=re.I | re.S)
    text = re.sub(r"\[/?[a-z]+(=[^\]]*)?\]", "", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"')
    text = re.sub(r"[ \t ﻿]+", " ", text)
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    return text.strip()


def mod_details(mod_id: int, domain: str = DEFAULT_DOMAIN, description_chars: int | None = 4000) -> dict[str, Any]:
    gid = game_id(domain)
    data = _post(MOD_QUERY, {"ids": [{"gameId": gid, "modId": int(mod_id)}]})
    nodes = (data.get("legacyMods") or {}).get("nodes") or []
    if not nodes:
        raise NexusError(f"mod {mod_id} not found on {domain}")
    mod = nodes[0]
    reqs = mod.pop("modRequirements", None) or {}
    nexus_reqs = ((reqs.get("nexusRequirements") or {}).get("nodes")) or []
    requirements = []
    for r in nexus_reqs:
        rid = r.get("modId")
        requirements.append(
            {
                "mod_id": int(rid) if rid and str(rid).isdigit() else None,
                "name": r.get("modName"),
                "notes": r.get("notes") or "",
                "external": bool(r.get("externalRequirement")),
                "url": r.get("url") or (mod_url(domain, int(rid)) if rid and str(rid).isdigit() else ""),
                "same_game": str(r.get("gameId")) == str(gid),
            }
        )
    mod["requirements"] = requirements
    mod["dlc_requirements"] = [
        (d.get("gameExpansion") or {}).get("name") for d in (reqs.get("dlcRequirements") or [])
    ]
    desc = bbcode_to_text(mod.get("description") or "")
    if description_chars and len(desc) > description_chars:
        desc = desc[:description_chars] + "\n…(truncated; use --full)"
    mod["description"] = desc
    mod["url"] = mod_url(domain, int(mod_id))
    mod["domain"] = domain
    return mod


FILES_QUERY = """
query($mod: ID!, $game: ID!){
  modFiles(modId: $mod, gameId: $game){
    fileId name version category sizeInBytes date description uri primary
  }
}"""


def mod_files(mod_id: int, domain: str = DEFAULT_DOMAIN, include_old: bool = False) -> list[dict[str, Any]]:
    gid = game_id(domain)
    data = _post(FILES_QUERY, {"mod": str(mod_id), "game": str(gid)})
    files = data.get("modFiles") or []
    out = []
    for f in files:
        cat = (f.get("category") or "").upper()
        if not include_old and cat not in CURRENT_CATEGORIES:
            continue
        out.append(
            {
                "file_id": f.get("fileId"),
                "name": f.get("name"),
                "version": f.get("version"),
                "category": cat,
                "size_bytes": int(f.get("sizeInBytes") or 0),
                "uploaded": f.get("date"),
                "file_name": f.get("uri"),
                "primary": bool(f.get("primary")),
                "description": bbcode_to_text(f.get("description") or ""),
                "download_page": download_page_url(domain, int(mod_id), f.get("fileId")),
            }
        )

    def order(f: dict[str, Any]) -> tuple[int, int]:
        cat = f["category"]
        rank = FILE_CATEGORY_ORDER.index(cat) if cat in FILE_CATEGORY_ORDER else len(FILE_CATEGORY_ORDER)
        return (rank, -(f["uploaded"] or 0))

    out.sort(key=order)
    return out


def open_download_page(mod_id: int, file_id: int | None, domain: str = DEFAULT_DOMAIN, launch: bool = True) -> str:
    url = download_page_url(domain, mod_id, file_id)
    if launch:
        webbrowser.open(url)
    return url
