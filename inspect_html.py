import cloudscraper
from bs4 import BeautifulSoup

url = "https://spankbang.com/s/japan/1/"

try:
    scraper = cloudscraper.create_scraper()
    response = scraper.get(url)
    print(f"Status: {response.status_code}")
    if response.status_code == 200:
        with open("page_dump.html", "w", encoding="utf-8") as f:
            f.write(response.text)
        print("Saved page_dump.html")

except Exception as e:
    print(e)
