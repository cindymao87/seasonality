import re
from urllib.parse import urljoin
import requests
from bs4 import BeautifulSoup
from models import Community

def _text(el):
    return " ".join(el.get_text(" ", strip=True).split()) if el else ""

def scrape_communities(base_url: str, session=None) -> list[Community]:
    s = session or requests.Session()
    s.headers.update({"User-Agent": "BellhavenOwnershipAuditor/1.0"})
    first = urljoin(base_url.rstrip("/") + "/", "communities")
    queue, seen_pages, details = [first], set(), {}
    home = s.get(base_url.rstrip("/") + "/", timeout=30)
    home.raise_for_status()
    home_soup = BeautifulSoup(home.text, "html.parser")
    for a in home_soup.find_all("a", href=True):
        href = urljoin(base_url.rstrip("/") + "/", a["href"])
        label = _text(a)
        if "/communities/" in href and label:
            details[href] = label
    while queue:
        page_url = queue.pop(0)
        if page_url in seen_pages:
            continue
        seen_pages.add(page_url)
        resp = s.get(page_url, timeout=30)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        for h in soup.find_all(["h2", "h3"]):
            a = h.find("a", href=True)
            if a:
                details[urljoin(page_url, a["href"])] = _text(a)
        for a in soup.find_all("a", href=True):
            label = _text(a).lower()
            href = urljoin(page_url, a["href"])
            if ("next" in label or re.search(r"[?&]page=\d+", href)) and href not in seen_pages:
                if urljoin(base_url, "/communities") in href:
                    queue.append(href)
    communities = []
    for detail_url, directory_name in details.items():
        r = s.get(detail_url, timeout=30)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        name = _text(soup.find("h1")) or directory_name
        address = city = state = postal = care = ""
        lines = [x.strip() for x in soup.get_text("\n").splitlines() if x.strip()]
        for i, line in enumerate(lines[:-1]):
            label = line.rstrip(":").lower()
            if label in {"address", "street address"}:
                address = lines[i+1]
            elif label in {"care offerings", "care", "services"}:
                care = lines[i+1]
        for i, line in enumerate(lines):
            m = re.fullmatch(r"([A-Za-z .'-]+),\s*([A-Z]{2})\s+(\d{5}(?:-\d{4})?)", line)
            if m:
                city, state, postal = m.group(1).strip(), m.group(2), m.group(3)
                if i > 0 and not address:
                    address = lines[i-1]
                break
        if not (city and state):
            for line in lines:
                m = re.fullmatch(r"([A-Za-z .'-]+),\s*([A-Z]{2})", line)
                if m:
                    city, state = m.group(1).strip(), m.group(2)
                    break
        communities.append(Community(name, address, city, state, postal, care, detail_url))
    return communities
