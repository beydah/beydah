"""Validate public featured repository links and local README images."""

import json
import os
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_CARDS = {
    "./assets/wrapped/card-dotagents.svg": "beydah/dotagents",
    "./assets/wrapped/card-n8n.svg": "beydah/n8n-automations",
    "./assets/wrapped/card-binance.svg": "beydah/binance-trading-bot",
    "./assets/wrapped/card-cv.svg": "beydah/cv-analyser",
}


class ProfileHTML(HTMLParser):
    def __init__(self, markdown):
        super().__init__()
        self.images = []
        self.cards = []
        self.link = None
        self.feed(markdown)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a":
            self.link = attrs.get("href")
        if tag == "img":
            src = attrs.get("src")
            self.images.append(src)
            if src in EXPECTED_CARDS:
                self.cards.append((src, self.link))
        if tag == "source":
            candidates = attrs.get("srcset", "").split(",")
            self.images.extend(candidate.split()[0] for candidate in candidates if candidate.split())

    def handle_endtag(self, tag):
        if tag == "a":
            self.link = None


def check_local_image(src):
    if not src:
        raise ValueError("Image is missing a src.")
    path = ROOT / src
    if not path.resolve().is_relative_to(ROOT) or not path.is_file():
        raise ValueError(f"Missing or out-of-tree image: {src}")
    if path.suffix.lower() == ".svg":
        if ElementTree.parse(path).getroot().tag != "{http://www.w3.org/2000/svg}svg":
            raise ValueError(f"Invalid SVG root: {src}")
    elif not path.stat().st_size:
        raise ValueError(f"Empty image: {src}")


def check_repository(url, expected):
    if not url:
        raise ValueError(f"Missing featured repository link: {expected}")
    link = urlsplit(url)
    repo = link.path.strip("/")
    if link.scheme != "https" or link.netloc != "github.com" or repo.lower() != expected:
        raise ValueError(f"Expected https://github.com/{expected}, found {url}.")
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "beydah-profile-check"}
    if token := os.environ.get("GH_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    request = Request(f"https://api.github.com/repos/{repo}", headers=headers)
    with urlopen(request, timeout=15) as response:
        metadata = json.load(response)
    if metadata["private"] or metadata["full_name"].lower() != expected:
        raise ValueError(f"Featured repository must be public and use its canonical link: {url}")


def main():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    profile = ProfileHTML(readme)
    cards = dict(profile.cards)
    if len(profile.cards) != len(EXPECTED_CARDS) or cards.keys() != EXPECTED_CARDS.keys():
        raise ValueError("README must show each of the four featured project cards exactly once.")
    local = sorted({src for src in profile.images if not src or not urlsplit(src).netloc}, key=str)
    for src in local:
        check_local_image(src)
    toolkit = readme.split("## Toolkit", 1)[1].split("<picture>", 1)[0]
    tools = re.findall(r'src="\./assets/wrapped/badge-([^"]+)\.svg"', toolkit)
    if len(tools) != 10 or len(set(tools)) != 10:
        raise ValueError("Toolkit must show ten distinct badges.")
    for src, url in cards.items():
        check_repository(url, EXPECTED_CARDS[src])
        print(f"Verified {url}")
    print(f"Verified {len(local)} local images and {len(tools)} Toolkit badges.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, URLError, ElementTree.ParseError) as error:
        raise SystemExit(f"Profile check failed: {error}") from error
