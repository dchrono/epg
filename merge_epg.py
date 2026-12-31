#!/usr/bin/env python3
"""Merge several XMLTV guides into one merged_epg.xml.gz (Python 3.8+, no extras)."""
import gzip, os, re, shutil, sys, tempfile, urllib.request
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

# ---- CHANNEL FILTER ----
# Station call letters for your local entries (every station listed is kept)
STATIONS = """
WABC WKBW WTEN WHAM WSYR WUTR WVNY
WXYZ WZZM WJRT WOTV WLAJ WGTU
WCBS WIVB WRGB WROC WTVH WWNY WBNG
WWJ WWMT WLNS WNEM WWTV
WFOR WTSP WKMG WPEC WINK WCTV WJAX
WNBC WPTZ
WTMJ WMTV WGBA WEAU WJFW
WTTG
WJBK WXMI WSMH WSYM WFQX
KPTV KLSR KMVU
WPIX
WCMU WXXI
CBMT CBUT CBRT CBXT CJNT CKVU CKAL CKEM
CFCF CIVT CFCN CFRN CFPL CIVI CKNY CKCW CKMI CIII CHAN
""".split()
# Keep every channel whose name STARTS with one of these
FAMILIES = ["skycinema", "skysports", "beinsport", "tsn"]
# Other spellings for names on your list
ALIASES = {
    "A&E": ["A and E"], "Al Jazerra": ["Al Jazeera", "Al Jazeera English"],
    "BET★": ["BET"], "Nickleodeon": ["Nickelodeon"], "NickToons": ["Nicktoons"],
    "CNN intl": ["CNN International"], "Fox_News": ["Fox News"],
    "MS NOW": ["MSNBC"], "E!": ["E! Entertainment", "E Entertainment Television"],
    "Freeform+": ["Freeform"], "LMN": ["Lifetime Movies", "Lifetime Movie Network"],
    "Nat Geo Wild": ["National Geographic Wild"], "OWN": ["Oprah Winfrey Network"],
    "Oxygen True Crime": ["Oxygen"], "Sundance TV": ["SundanceTV"],
    "WeTV": ["WE tv"], "Discovery Science": ["Science"], "SyFy": ["Syfy"],
    "FS1": ["Fox Sports 1"], "FS2": ["Fox Sports 2"], "NHL": ["NHL Network"],
    "MLB": ["MLB Network"], "NBA Network": ["NBA TV"], "Food": ["Food Network"],
    "Showtime": ["Paramount+ with Showtime"], "MovieSphere by Lionsgate": ["MovieSphere"],
}
# Keep everything from these sources (Greek names are often in Greek letters)
KEEP_ALL = ["share-gr", "iptv-gr", "dummy"]
NOISE = {"hd", "fhd", "uhd", "sd", "hdtv", "channel", "network", "the", "east", "feed",
         "us", "us2", "ca", "ca2", "uk", "uk1"}
CALLS = re.compile(r"(?<![A-Z])(" + "|".join(STATIONS) + r")(?:[-.]?(?:DT|TV|HD|LD|CD)\d?)?(?![A-Z])")

def key(text):
    text = re.sub(r"[.\s]and[.\s]", "&", (text or "").casefold())
    return "".join(t for t in re.findall(r"[^\W_]+|[&+!]", text) if t not in NOISE)

def select(found):
    with open("channels.txt", encoding="utf-8-sig") as f:
        names = [l.split(",", 1)[-1].strip() if l.startswith("#EXTINF") else l.strip() for l in f]
    wanted = {}
    for name in filter(None, names):
        for variant in [name] + ALIASES.get(name, []):
            wanted[key(variant)] = name
    kept, hit = [], set()
    for tag, cid, ch in found:
        labels = [cid or ""] + [d.text or "" for d in ch.findall("display-name")]
        keys = [key(x) for x in labels]
        matches = {wanted[k] for k in keys if k in wanted}
        hit |= matches
        if (matches or tag in KEEP_ALL
                or any(k.startswith(f) for k in keys for f in FAMILIES)
                or any(CALLS.search(x.upper()) for x in labels)):
            kept.append((tag, cid, ch))
    missing = sorted(set(filter(None, names)) - hit)
    print(f"Kept {len(kept)} of {len(found)} entries")
    print("No name match (local and Greek ones may still be covered):", ", ".join(missing))
    return kept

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

        found = select(found)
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
