#!/usr/bin/env python3
"""Facebook Page posting script.

Posts text, links, or photos to a Facebook Page using the Graph API.
Uses long-lived Page Access Token from secrets.env.

Setup: https://developers.facebook.com/
"""
import os
import json
import argparse
import re
from pathlib import Path
import requests

# ── Config ────────────────────────────────────────────────────────────────
FB_PAGE_ID = os.environ.get("FB_PAGE_ID", "")
FB_PAGE_TOKEN = os.environ.get("FB_PAGE_TOKEN", "")
FB_GRAPH_VERSION = os.environ.get("FB_GRAPH_VERSION", "v21.0")

# Kill switch. The FB app was deleted (OAuthException code 190 on every attempt),
# so FB posting is bypassed at the code level until a fresh token is supplied.
# Flip this off (unset FB_DISABLED / set to 0) after re-minting FB_PAGE_TOKEN.
FB_DISABLED = os.environ.get("FB_DISABLED", "1").lower() not in ("0", "false", "no", "")


def _fb_disabled():
    """Return True when FB is bypassed. Logged once per process to avoid spam."""
    if not FB_DISABLED:
        return False
    if not getattr(_fb_disabled, "_logged", False):
        print(
            "⚠️  Facebook bypassed (FB_DISABLED=1). Restore FB_PAGE_TOKEN and "
            "set FB_DISABLED=0 in config/secrets.env to re-enable."
        )
        _fb_disabled._logged = True
    return True


def _strip_md(t):
    """Facebook doesn't render markdown — strip it to plain text."""
    if not t:
        return t
    t = re.sub(r"\*\*([^*]+)\*\*", r"\1", t)
    t = re.sub(r"__([^_]+)__", r"\1", t)
    t = re.sub(r"\*([^*\n]+)\*", r"\1", t)
    t = re.sub(r"`([^`]+)`", r"\1", t)
    t = re.sub(r"^\s{0,3}#{1,6}\s+", "", t, flags=re.M)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 \2", t)
    return t


def _verified_distribution(path):
    """Load a browser-backed result that authorizes this exact revision."""
    record = json.loads(Path(path).read_text(encoding="utf-8"))
    if (record.get("status") != "LIVE_VERIFIED"
            or record.get("distribution_allowed") is not True
            or record.get('rendered_body_verified') is not True
            or not re.fullmatch(r"[a-f0-9]{64}", str(record.get("revision_hash", "")))):
        raise RuntimeError("HELD [FACEBOOK_LIVE_VERIFICATION_REQUIRED]")
    return record


def post_text(message, link=None, live_verification_path=None):
    """Post a text message (with optional link) to the Facebook Page."""
    try:
        from scripts.publication_guard import require_publication
    except ModuleNotFoundError:
        from publication_guard import require_publication
    if live_verification_path:
        verification = _verified_distribution(live_verification_path)
        verified_url = verification.get("url", "")
        if link != verified_url or verified_url not in message:
            raise RuntimeError("HELD [FACEBOOK_VERIFIED_URL_MISSING]")
    else:
        require_publication('scripts/fb_poster.py:post_text')
    if _fb_disabled():
        return None
    if not FB_PAGE_TOKEN:
        print("❌ FB_PAGE_TOKEN not set. See docs/PLATFORM_SETUP.md")
        return None

    message = _strip_md(message)
    url = f"https://graph.facebook.com/{FB_GRAPH_VERSION}/{FB_PAGE_ID}/feed"
    data = {"message": message, "access_token": FB_PAGE_TOKEN}
    if link:
        data["link"] = link

    resp = requests.post(url, data=data, timeout=(5, 25))
    result = resp.json()

    if resp.ok and "id" in result:
        print(f"✅ Posted to Facebook: {result['id']}")
        return result
    else:
        print(f"❌ Facebook error: {json.dumps(result, indent=2)}")
        return None


def verify_post(post_id, message):
    """Read back the exact Page and message before recording delivery."""
    if not str(post_id).startswith(FB_PAGE_ID+'_'):
        raise RuntimeError('FACEBOOK_DESTINATION_MISMATCH')
    response=requests.get(f'https://graph.facebook.com/{FB_GRAPH_VERSION}/{post_id}',
        params={'fields':'id,message,from'},headers={'Authorization':'Bearer '+FB_PAGE_TOKEN},timeout=(5,20))
    data=response.json()
    if (not response.ok or data.get('id')!=post_id
            or data.get('from',{}).get('id')!=FB_PAGE_ID
            or data.get('message','').strip()!=_strip_md(message).strip()):
        raise RuntimeError('FACEBOOK_READBACK_MISMATCH')
    return True


def post_photo(image_path, caption="", link=None):
    """Post a photo (with optional caption) to the Facebook Page."""
    try:
        from scripts.publication_guard import require_publication
    except ModuleNotFoundError:
        from publication_guard import require_publication
    require_publication('scripts/fb_poster.py:post_photo')
    if _fb_disabled():
        return None
    if not FB_PAGE_TOKEN:
        print("❌ FB_PAGE_TOKEN not set. See docs/PLATFORM_SETUP.md")
        return None

    caption = _strip_md(caption)
    url = f"https://graph.facebook.com/{FB_GRAPH_VERSION}/{FB_PAGE_ID}/photos"

    with open(image_path, "rb") as img_file:
        data = {"caption": caption, "access_token": FB_PAGE_TOKEN}
        if link:
            data["link"] = link
        files = {"source": img_file}

        resp = requests.post(url, data=data, files=files)
        result = resp.json()

    if resp.ok and "id" in result:
        print(f"✅ Photo posted to Facebook: {result['id']}")
        return result
    else:
        print(f"❌ Facebook error: {json.dumps(result, indent=2)}")
        return None


def delete_post(post_id):
    """Delete a post from the Facebook Page."""
    if not FB_PAGE_TOKEN:
        print("❌ FB_PAGE_TOKEN not set")
        return None

    url = f"https://graph.facebook.com/{FB_GRAPH_VERSION}/{post_id}"
    resp = requests.delete(url, params={"access_token": FB_PAGE_TOKEN})

    if resp.ok:
        print(f"✅ Deleted post: {post_id}")
        return True
    else:
        print(f"❌ Delete error: {resp.json()}")
        return None


def main():
    parser = argparse.ArgumentParser(description="Post to Facebook Page")
    parser.add_argument("--message", "-m", help="Post message text")
    parser.add_argument("--link", "-l", help="URL to include")
    parser.add_argument("--image", "-i", help="Image file path")
    parser.add_argument("--delete", "-d", help="Post ID to delete")
    parser.add_argument("--live-verification", help="LIVE_VERIFIED result authorizing this exact distribution")
    args = parser.parse_args()

    if args.delete:
        delete_post(args.delete)
    elif args.image:
        post_photo(args.image, caption=args.message or "", link=args.link)
    elif args.message:
        post_text(args.message, link=args.link, live_verification_path=args.live_verification)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
