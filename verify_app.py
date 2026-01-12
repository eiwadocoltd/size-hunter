from app import search_spankbang, download_video

print("Testing Scraping...")
results = search_spankbang("japan", pages=1, min_duration_minutes=10)
print(f"Found {len(results)} videos.")
if results:
    first_video = results[0]
    print("First video:", first_video)
    
    # Optional: Test download (commented out to save time/bandwidth unless requested)
    # print("Testing Download...")
    # success, msg = download_video(first_video['url'], "Test Video")
    # print(f"Download Result: {success}, {msg}")
else:
    print("No videos found to test.")
