#!/usr/bin/env python3
"""Merge several XMLTV guides into one merged_epg.xml.gz (Python 3.8+, no extras)."""
import gzip, os, shutil, sys, tempfile, urllib.request
import xml.etree.ElementTree as ET

# ---- SETTINGS ----
OUTPUT = "merged_epg.xml.gz"

E = "https://epgshare01.online/epgshare01/epg_ripper_"
I = "https://iptv-epg.org/files/epg-"
# Order = priority: the first source with a channel ID keeps that ID.
SOURCES = [
    ("share-us", E + "US2.xml.gz"),
    ("share-uslocal", E + "US_LOCALS1.xml.gz"),
    ("share-ussport", E + "US_SPORTS1.xml.gz"),
    ("share-ca", E + "CA2.xml.gz"),
    ("share-uk", E + "UK1.xml.gz"),
    ("share-gr", E + "GR1.xml.gz"),
    ("iptv-us", I + "us.xml"),
    ("iptv-ca", I + "ca.xml"),
    ("iptv-uk", I + "uk.xml"),
    ("iptv-gr", I + "gr.xml"),
    ("roku", "https://github.com/matthuisman/i.mjh.nz/raw/master/Roku/all.xml"),
    ("pluto", "https://i.mjh.nz/PlutoTV/all.xml.gz"),
    ("samsung-ca", "https://i.mjh.nz//SamsungTVPlus/ca.xml"),
    ("plex-gb", "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/refs/heads/master/Plex/gb.xml"),
    ("dummy", E + "DUMMY_CHANNELS.xml.gz"),
]
# ------------------

def download(url, path):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as r, open(path, "wb") as f:
        shutil.copyfileobj(r, f)

def elements(path, tag):
    with open(path, "rb") as f:
        zipped = f.read(2) == b"\x1f\x8b"
    with (gzip.open if zipped else open)(path, "rb") as f:
        context = ET.iterparse(f, events=("start", "end"))
        _, root = next(context)
        for event, el in context:
            if event == "end" and el.tag in ("channel", "programme"):
                if el.tag == tag:
                    yield el
                root.clear()

def main():
    with tempfile.TemporaryDirectory() as tmp:
        files, found = {}, []
        for tag, url in SOURCES:
            print("Downloading", tag)
            files[tag] = os.path.join(tmp, tag)
            try:
                download(url, files[tag])
                for ch in elements(files[tag], "channel"):
                    cid = ch.get("id")
                    found.append((tag, cid, ch))
            except Exception as err:
                # Stop, so yesterday's good file (and your assignments) stay intact.
                sys.exit(f"FAILED on {tag}: {err}\nOld guide left unchanged.")

        ids, used, seen, channels = {}, set(), set(), []
        for tag, cid, ch in found:
            name = "".join(c for c in (ch.findtext("display-name") or "").casefold() if c.isalnum())
            if (tag, cid) in ids or (cid, name) in seen:
                continue  # true duplicate: same ID and same name
            seen.add((cid, name))
            new = cid
            if new in used:  # same ID, different name: keep both
                new = f"{cid}@{tag}"
                for d in ch.findall("display-name"):
                    d.text = f"{d.text} [{tag}]"
            used.add(new)
            ids[(tag, cid)] = new
            ch.set("id", new)
            channels.append(ch)

        part = OUTPUT + ".part"
        with gzip.open(part, "wb") as out:
            out.write(b'<?xml version="1.0" encoding="UTF-8"?>\n<tv>\n')
            for ch in channels:
                out.write(ET.tostring(ch, encoding="utf-8"))
            for tag, _ in SOURCES:
                print("Merging", tag)
                for p in elements(files[tag], "programme"):
                    new = ids.get((tag, p.get("channel")))
                    if new is None:
                        continue
                    p.set("channel", new)
                    out.write(ET.tostring(p, encoding="utf-8"))
            out.write(b"</tv>\n")
        os.replace(part, OUTPUT)
    print(f"Done: {len(channels)} channels, {os.path.getsize(OUTPUT)/1e6:.1f} MB")

if __name__ == "__main__":
    main()
