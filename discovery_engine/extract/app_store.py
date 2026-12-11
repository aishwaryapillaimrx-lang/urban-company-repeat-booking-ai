"""One-off script: fetch App Store review pages for Urban Company India from the RSS feed.
Saves the reviews to `uc_app_store_india_all.xlsx`."""

import requests, pandas as pd, time

APP_ID, COUNTRY = "1032480595", "in"
rows = []
for page in range(1, 11):
    url = (f"https://itunes.apple.com/{COUNTRY}/rss/customerreviews/"
           f"page={page}/id={APP_ID}/sortby=mostrecent/json")
    r = requests.get(url, timeout=30, headers={"User-Agent": "uc-feedback-research/0.1"})
    if r.status_code != 200:
        print("Stopped at page", page, r.status_code); break
    entries = r.json().get("feed", {}).get("entry", [])
    if not entries:
        break
    for e in entries:
        if "im:rating" not in e:
            continue
        rows.append({
            "review_id": e["id"]["label"],
            "date": e["updated"]["label"],
            "rating": e["im:rating"]["label"],
            "title": e["title"]["label"],
            "review": e["content"]["label"],
            "author": e["author"]["name"]["label"],
            "version": e["im:version"]["label"],
        })
    time.sleep(2)

df = pd.DataFrame(rows).drop_duplicates("review_id")
df.to_excel("uc_app_store_india_all.xlsx", index=False)
print(len(df), "reviews saved")