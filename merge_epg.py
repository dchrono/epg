#!/usr/bin/env python3
"""Merge several XMLTV guides into one merged_epg.xml.gz (Python 3.8+, no extras)."""
import gzip, os, re, shutil, sys, tempfile, urllib.request
import xml.etree.ElementTree as ET
from collections import Counter

# ---- SETTINGS ----
OUTPUT = "merged_epg.xml.gz"

E = "https://epgshare01.online/epgshare01/epg_ripper_"
I = "https://iptv-epg.org/files/epg-"
# Order = priority: IPTV-EPG is primary; EPGshare and other feeds are fallbacks.
SOURCES = [
    ("iptv-us", I + "us.xml"),
    ("iptv-ca", I + "ca.xml"),
    ("iptv-uk", I + "uk.xml"),
    ("iptv-gr", I + "gr.xml"),
    ("share-us", E + "US2.xml.gz"),
    ("share-uslocal", E + "US_LOCALS1.xml.gz"),
    ("share-ussport", E + "US_SPORTS1.xml.gz"),
    ("share-ca", E + "CA2.xml.gz"),
    ("share-in", E + "IN1.xml.gz"),
    ("share-uk", E + "UK1.xml.gz"),
    ("share-gr", E + "GR1.xml.gz"),
    # Broad EPGshare catalogue; exclusive-channel filtering below prevents it
    # from overriding the dedicated IPTV-EPG listings.
    ("share-all", E + "ALL_SOURCES1.xml.gz"),
    ("share-plex", E + "PLEX1.xml.gz"),
    ("roku", "https://github.com/matthuisman/i.mjh.nz/raw/master/Roku/all.xml"),
    ("pluto", "https://i.mjh.nz/PlutoTV/all.xml.gz"),
    ("samsung-ca", "https://i.mjh.nz//SamsungTVPlus/ca.xml"),
    ("samsung-us", "https://i.mjh.nz/SamsungTVPlus/us.xml.gz"),
    ("plex-us", "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/refs/heads/master/Plex/us.xml"),
    ("plex-gb", "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/refs/heads/master/Plex/gb.xml"),
    # Dedicated EPGshare source for placeholder channels and their programme data.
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
KTVI WNNE KFXO
WJBK WXMI WSMH WSYM WFQX
KPTV KLSR KMVU
WPIX
WCMU WXXI
CBMT CBUT CBRT CBXT CJNT CKVU CKAL CKEM
CFCF CIVT CFCN CFRN CFPL CIVI CKNY CKCW CKMI CIII CHAN
""".split()
# Keep every channel whose normalized name STARTS with one of these.
FAMILIES = [
    "skycinema", "skysports", "beinsport", "tsn",
    "action+", "actionplus",
    "freemovies+", "freemoviesplus",
    "horror+", "horrorplus",
    "christmas+", "christmasplus",
    "starmovies", "staraction", "starsaction",
]
# Other spellings for names on your list. Each key is a canonical name in channels.txt.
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
    "Showtime": ["Paramount+ with Showtime"], "MovieSphere by Lionsgate": ["MovieSphere", "PEACOCKTV - MovieSphere by Lionsgate"], "MovieSphere by Lionsgate": ["MovieSphere", "Moviesphere.au", "PEACOCKTV - MovieSphere by Lionsgate"],
    "BOUNCE": ["Bounce TV", "Bounce"],
    "FXM": ["FX Movie Channel", "FX Movies", "FX Movie", "FXM"],
    "Laff More!": ["Laff More", "LAFF More!", "LaffMore"],
    "OUTtv Proud": ["OUTtvProud", "OUTtv Proud"],
    "POSITV": ["POITIV", "POSITIV TV", "POSITV TV", "POSITIV", "POSI TV"],
    "At the Movies by WB": ["At the Movies (WB)", "At the Movies by Warner Bros.", "At the Movies"],
    "Classic Cinema by WB": ["Classic Cinema (WB)", "Classic Cinema by Warner Bros.", "Classic Cinema"],
    "Star Movies": ["Star Movies HD", "STAR Movies", "Star Movies Select HD"],
    "Sony Movies": ["Sony Movie Channel", "Sony Movie Channel HD", "Sony Movies"],
    "MGM Presents (Western)": ["MGM Presents: Westerns", "MGM Presents Westerns", "MGM Presents Western"],
    "Star Action": ["Star Action", "STAR ACTION", "Star Action HD", "Stars Action"],
    "Entertainment Tonight": ["ET"],
}
# Confirmed IPTV-EPG-exclusive channels. US brands use iptv-us; Canadian
# English- and French-language services use iptv-ca. These rules apply to
# channel definitions AND programme records from every other source.
EXCLUSIVE_US = [
    "Disney Channel", "Disney Junior", "Disney XD", "Nickelodeon",
    "Nicktoons", "Nick Jr.", "Cartoon Network", "Boomerang",
    "Discovery Channel", "Discovery Science", "Discovery Life", "Animal Planet",
    "TLC", "Investigation Discovery", "History Channel", "History2 / H2",
    "A&E", "AMC", "HBO", "HBO2", "HBO Family", "Cinemax", "Showtime",
    "Starz", "FX", "FXX", "FXM", "Comedy Central", "MTV", "VH1", "E!",
    "Bravo", "USA Network", "Syfy", "Lifetime", "Freeform",
    "National Geographic", "Nat Geo Wild", "Food Network", "ABC", "CBS", "NBC", "FOX",
    "The CW", "PBS", "MyNetworkTV", "MeTV", "Ion Television",
]
EXCLUSIVE_CA = [
    "CBC", "CBC News Network", "CTV", "CTV2", "Global", "Citytv", "CHCH",
    "CP24", "CTV News Channel", "Showcase", "W Network", "YTV", "Treehouse",
    "Family Channel", "CMT Canada", "Much", "Slice", "HGTV Canada",
    "Food Network Canada", "History Canada", "National Geographic Canada",
    "Discovery Canada", "TSN", "Sportsnet", "BNN Bloomberg", "CPAC English",
    "APTN English", "ICI Radio-Canada Télé", "TVA", "Noovo", "Télé-Québec",
    "RDS", "LCN", "TV5 Québec Canada", "Canal D", "Historia", "Séries Plus",
    "Z", "VRAK",
]

# Common display-name variants. Matching is exact after normalization, so a
# channel such as Fox News or Disney Junior is not mistaken for FOX/Disney.
EXCLUSIVE_ALIASES = {
    "Disney Channel": ["Disney Channel US", "Disney Channel USA"],
    "Nick Jr.": ["Nick Jr", "Nickelodeon Jr"],
    "History2 / H2": ["History 2", "History2", "H2", "History Channel 2"],
    "A&E": ["A and E", "A & E", "A&E Network"],
    "E!": ["E! Entertainment", "E Entertainment Television"],
    "Nat Geo Wild": ["National Geographic Wild", "Nat Geo Wild"],
    "FXM": ["FX Movie Channel", "FX Movies", "FX Movie"],
    "Food Network": ["Food Network US", "Food Network USA", "Food Network (US)"],
    "Adult Swim": ["Adult Swim US", "Adult Swim USA", "Adult Swim (US)"],
    "The CW": ["CW", "CW Network"],
    "MyNetworkTV": ["My Network TV", "MyNetwork TV"],
    "Ion Television": ["ION", "ION TV", "ION Television"],
    "CBC News Network": ["CBC News", "CBC Newsworld"],
    "CTV News Channel": ["CTV Newsnet"],
    "W Network": ["W Network Canada"],
    "Food Network Canada": ["Food Network CA"],
    "History Canada": ["History Channel Canada", "History (Canada)"],
    "National Geographic Canada": ["National Geographic CA", "Nat Geo Canada"],
    "Discovery Canada": ["Discovery Channel Canada"],
    "ICI Radio-Canada Télé": ["Ici Radio Canada Tele", "Radio-Canada Télé", "Radio Canada Television"],
    "Télé-Québec": ["Tele Quebec", "Télé Quebec"],
    "TV5 Québec Canada": ["TV5 Quebec", "TV5 Quebec Canada"],
    "Séries Plus": ["Series Plus", "Séries+"],
}

# Locale/language suffixes commonly appended by EPG providers. Removing these
# only at the end catches e.g. "Disney Channel GR" without broad substring
# matching unrelated channels.
LOCALE_SUFFIXES = {
    "gr", "greece", "greek", "ellada", "el", "es", "esp", "espana",
    "spain", "españa", "spanish", "pt", "por", "portugal", "portuguese", "br",
    "de", "ger", "germany", "german", "fr", "fra", "french", "it",
    "ita", "italy", "italian", "nl", "dutch", "ru", "russian", "tr",
    "turkish", "ar", "arabic", "pl", "polish", "ro", "romanian",
    "hu", "hungarian", "cz", "czech", "sk", "slovak", "hr",
    "croatian", "rs", "serbian", "bg", "bulgarian", "se", "swedish",
    "no", "norwegian", "dk", "danish", "fi", "finnish", "latino",
    "latam", "latin", "international", "world",
}

def _strip_locale_suffix(normalized):
    # key() has already removed punctuation and quality words.
    changed = True
    while changed:
        changed = False
        for suffix in sorted(LOCALE_SUFFIXES, key=len, reverse=True):
            if normalized.endswith(suffix) and len(normalized) > len(suffix) + 2:
                normalized = normalized[:-len(suffix)]
                changed = True
                break
    return normalized


# These channel groups are retained even if not currently listed in channels.txt.
PINNED_CHANNELS = {
    "Smithsonian Channel": ["Smithsonian Channel"],
    "TCM": ["TCM", "Turner Classic Movies", "Turner Classic"],
    "BOUNCE": ["Bounce TV", "Bounce"],
    "FXM": ["FX Movie Channel", "FX Movies", "FX Movie", "FXM"],
    "Laff More!": ["Laff More", "LAFF More!", "LaffMore"],
    "OUTtv Proud": ["OUTtvProud", "OUTtv Proud"],
    "POSITV": ["POITIV", "POSITIV TV", "POSITV TV", "POSITIV", "POSI TV"],
    "At the Movies by WB": ["At the Movies (WB)", "At the Movies by Warner Bros.", "At the Movies"],
    "Classic Cinema by WB": ["Classic Cinema (WB)", "Classic Cinema by Warner Bros.", "Classic Cinema"],
    "Star Movies": ["Star Movies", "Star Movies HD", "Star Movies Select HD"],
    "Star Action": ["Star Action", "STAR ACTION", "Star Action HD", "Stars Action"],
}
# Keep everything from these sources (Greek names are often in Greek letters).
# share-all is intentionally not here: it is filtered through channels.txt.
KEEP_ALL = ["iptv-us", "share-gr", "iptv-gr", "dummy"]
NOISE = {"hd", "fhd", "uhd", "sd", "hdtv", "channel", "network", "the", "east", "feed",
         "us", "us2", "ca", "ca2", "uk", "uk1"}
CALLS = re.compile(r"(?<![A-Z])(" + "|".join(STATIONS) + r")(?:[-.]?(?:DT|TV|HD|LD|CD)\d?)?(?![A-Z])")
RADIO_WORD = re.compile(r"(?<![A-Z0-9])radio(?![A-Z0-9])", re.I)
RADIO_SUFFIX = re.compile(r"(?:^|[._-])(?:fm|am)(?:[._-]|\d|$)", re.I)
VIG_WORD = re.compile(r"(?<![A-Z0-9])VIG(?![A-Z0-9])", re.I)
UK_WORD = re.compile(r"(?<![A-Z0-9])UK(?![A-Z0-9])", re.I)
XITE_WORD = re.compile(r"(?<![A-Z0-9])xite(?![A-Z0-9])", re.I)


def key(text):
    text = re.sub(r"[.\s]and[.\s]", "&", (text or "").casefold())
    return "".join(t for t in re.findall(r"[^\W_]+|[&+!]", text) if t not in NOISE)


EXCLUSIVE_SOURCE_BY_KEY = {}
for _tag, _channels in (("iptv-us", EXCLUSIVE_US), ("iptv-ca", EXCLUSIVE_CA)):
    for _channel in _channels:
        for _variant in [_channel] + EXCLUSIVE_ALIASES.get(_channel, []):
            EXCLUSIVE_SOURCE_BY_KEY[key(_variant)] = _tag

def exclusive_source(labels):
    """Return the sole permitted IPTV-EPG source for a confirmed channel."""
    # `key()` intentionally drops generic words such as "network", which
    # makes Food Network and Food Network Canada collide. Keep the country
    # distinction explicit before applying the general normalized lookup.
    joined = " ".join(labels).casefold()
    if "food network" in joined:
        return "iptv-ca" if re.search(r"\b(canada|canadian|ca)\b", joined) else "iptv-us"
    for label in labels:
        normalized = _strip_locale_suffix(key(label))
        if normalized in EXCLUSIVE_SOURCE_BY_KEY:
            return EXCLUSIVE_SOURCE_BY_KEY[normalized]
    return None


def is_radio(cid, labels):
    """Identify radio-labelled services and IDs with explicit AM/FM suffixes.

    Radio-Canada-branded television services are not radio stations, so they are
    exempt unless their display name explicitly identifies a radio service.
    """
    id_text = cid or ""
    text = " ".join([id_text] + labels)
    if RADIO_WORD.search(text):
        normalized = " ".join(re.findall(r"[a-z0-9]+", text.casefold()))
        if "radio canada" in normalized and re.search(r"\b(?:tele|télé|tv)\b", text, re.I):
            return False
        return True
    return bool(RADIO_SUFFIX.search(id_text))


# US Adult Swim on EPGshare. Its ID also names Cartoon Network, so match it exactly.
ADULT_SWIM_ID = "AdultSwim.com.Cartoon.Network.us2"


def excluded(tag, cid, labels):
    if cid == ADULT_SWIM_ID and tag in ("share-us", "share-all"):
        return None
    text = " ".join([cid or ""] + labels)
    permitted_source = exclusive_source(labels)
    if permitted_source and tag != permitted_source:
        return f"IPTV-EPG exclusive ({permitted_source})"
    # Channels that must come from one particular source.
    keys = {key(x) for x in labels}
    if tag != "iptv-us" and keys & {"action+", "actionplus"}:
        return "Action Plus: iptv-epg only"
    if tag.startswith("share-") and any("mgmpresents" in k for k in keys):
        return "MGM Presents: not from epgshare"
    # Remove XITE under any name/ID variant, from every source.
    if XITE_WORD.search(text):
        return "XITE"
    # Exclude UK Sky Sports+ only when the record is explicitly marked VIG.
    is_uk = tag in ("share-uk", "iptv-uk") or UK_WORD.search(text)
    compact = re.sub(r"[^a-z0-9+]", "", text.casefold())
    is_sky_sports_plus = "skysports+" in compact or "skysportsplus" in compact
    if is_uk and is_sky_sports_plus and VIG_WORD.search(text):
        return "UK VIG Sky Sports+"
    if is_radio(cid, labels):
        return "radio"
    return None


def select(found):
    with open("channels.txt", encoding="utf-8-sig") as f:
        names = [l.split(",", 1)[-1].strip() if l.startswith("#EXTINF") else l.strip() for l in f]
    wanted = {}
    for name in filter(None, names):
        for variant in [name] + ALIASES.get(name, []):
            wanted[key(variant)] = name

    pinned_keys = {key(variant) for variants in PINNED_CHANNELS.values()
                   for variant in variants}
    kept, hit = [], set()
    removed = Counter()
    for tag, cid, ch in found:
        labels = [cid or ""] + [d.text or "" for d in ch.findall("display-name")]
        reason = excluded(tag, cid, labels)
        if reason:
            removed[reason] += 1
            continue
        keys = [key(x) for x in labels]
        matches = {wanted[k] for k in keys if k in wanted}
        hit |= matches
        pinned_match = any(k in pinned_keys for k in keys)
        # Always keep these two requested US services (Food Network from
        # IPTV-EPG; Adult Swim from IPTV-EPG or EPGshare), even if they
        # are absent from channels.txt.
        bases = {_strip_locale_suffix(k) for k in keys}
        restored_us = (
            (tag == "iptv-us" and "foodnetwork" in bases)
            or (tag in ("iptv-us", "share-us", "share-all") and "adultswim" in bases)
        )
        samsung_et = tag == "samsung-us" and cid == "USAJ350011506"
        adult_swim = cid == ADULT_SWIM_ID and tag in ("share-us", "share-all")
        if adult_swim:  # put a clear name first so players show "Adult Swim"
            name = ET.Element("display-name")
            name.text = "Adult Swim"
            ch.insert(0, name)
        if (adult_swim or matches or pinned_match or restored_us or samsung_et or tag in KEEP_ALL
                or any(k.startswith(f) for k in keys for f in FAMILIES)
                or any(CALLS.search(x.upper()) for x in labels)):
            if samsung_et and not any(key(d.text) == key("Entertainment Tonight")
                                      for d in ch.findall("display-name")):
                full_name = ET.Element("display-name")
                full_name.text = "Entertainment Tonight"
                ch.insert(0, full_name)
            kept.append((tag, cid, ch))
    missing = sorted(set(filter(None, names)) - hit)
    print(f"Kept {len(kept)} of {len(found)} entries")
    print("Removed by exclusion:", ", ".join(f"{k}={v}" for k, v in sorted(removed.items())) or "none")
    print("No name match (local, pinned, and Greek ones may still be covered):", ", ".join(missing))
    return kept


def main():
    with tempfile.TemporaryDirectory() as tmp:
        files, found = {}, []
        source_channels = Counter()
        for tag, url in SOURCES:
            print("Downloading", tag)
            files[tag] = os.path.join(tmp, tag)
            try:
                download(url, files[tag])
                for ch in elements(files[tag], "channel"):
                    cid = ch.get("id")
                    found.append((tag, cid, ch))
                    source_channels[tag] += 1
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
        source_programmes = Counter()
        with gzip.open(part, "wb") as out:
            out.write(b'<?xml version="1.0" encoding="UTF-8"?>\n<tv>\n')
            for ch in channels:
                out.write(ET.tostring(ch, encoding="utf-8"))
            for tag, _ in SOURCES:
                print("Merging", tag)
                for p in elements(files[tag], "programme"):
                    source_programmes[tag] += 1
                    new = ids.get((tag, p.get("channel")))
                    if new is None:
                        continue
                    p.set("channel", new)
                    out.write(ET.tostring(p, encoding="utf-8"))
            out.write(b"</tv>\n")
        os.replace(part, OUTPUT)
    if "dummy" in source_channels:
        print(f"DUMMY loaded: {source_channels['dummy']} channel records; "
              f"{source_programmes['dummy']} programme records scanned.")
    print(f"Done: {len(channels)} channels, {os.path.getsize(OUTPUT)/1e6:.1f} MB")


if __name__ == "__main__":
    main()
