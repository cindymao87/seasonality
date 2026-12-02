import json, os
from dotenv import load_dotenv
from scraper import scrape_communities
from crm_client import CRMClient
from matching import build_proposals
from store import Store

def main():
    load_dotenv()
    base = os.getenv("WEBSITE_BASE","https://analyst-assessment-production.up.railway.app")
    api = os.getenv("CRM_API_BASE","https://analyst-assessment-production.up.railway.app/api/v1")
    token = os.getenv("CRM_API_TOKEN")
    if not token:
        raise SystemExit("Set CRM_API_TOKEN in .env before running.")
    communities = scrape_communities(base)
    client = CRMClient(api, token)
    accounts = client.list_accounts()
    with open("communities.json","w") as f: json.dump([c.to_dict() for c in communities],f,indent=2)
    with open("crm_accounts.json","w") as f: json.dump(accounts,f,indent=2)
    proposals = build_proposals(communities, accounts)
    db = Store(os.getenv("DATABASE_PATH","review_queue.sqlite3"))
    db.upsert_proposals(proposals)
    print(f"Scraped {len(communities)} communities; fetched {len(accounts)} CRM accounts; generated {len(proposals)} proposals.")
    print("Pending decisions:", len(db.rows("pending")))
    print("No CRM writes were performed.")

if __name__ == "__main__":
    main()
