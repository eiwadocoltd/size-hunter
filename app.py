import streamlit as st
import time
import re
import os
import requests
import urllib.parse
import json
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager
from bs4 import BeautifulSoup
import yt_dlp

# --- 1. 設定 & データ管理 ---
st.set_page_config(page_title="Size Hunter", layout="wide", initial_sidebar_state="collapsed")
st.title("📱 Size Hunter (Mobile)")
st.caption("巨大動画リンク抽出＆ダウンローダー")

# 一時データ保存用
TEMP_DIR = "temp_downloads"
if not os.path.exists(TEMP_DIR): os.makedirs(TEMP_DIR)

# 保存されたURLの読み書き
DATA_DIR = "app_data"
if not os.path.exists(DATA_DIR): os.makedirs(DATA_DIR)
URLS_FILE = os.path.join(DATA_DIR, "saved_urls.json")

def load_saved_urls():
    if os.path.exists(URLS_FILE):
        with open(URLS_FILE, 'r', encoding='utf-8') as f:
            return json.load(f)
    return ["https://twimgdl.com/latest_videos.php", "https://twivideo.net/?ranking"]

def save_new_url(new_url):
    urls = load_saved_urls()
    if new_url not in urls:
        urls.append(new_url)
        with open(URLS_FILE, 'w', encoding='utf-8') as f:
            json.dump(urls, f, ensure_ascii=False, indent=2)

# --- 2. ブラウザ起動関数 (ヘッドレスモード) ---
def setup_headless_driver():
    options = Options()
    options.add_argument("--headless")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/110.0.0.0 Safari/537.36")

    try:
        # Streamlit Cloud環境 (Linux) かどうかの判定
        # packages.txt で入れた chromium が、通常 /usr/bin/chromium にある
        if os.path.exists("/usr/bin/chromium"):
            options.binary_location = "/usr/bin/chromium"
            service = Service("/usr/bin/chromedriver")
            driver = webdriver.Chrome(service=service, options=options)
        else:
            # ローカル環境 (Macなど)
            # webdriver_manager を使う
            service = Service(ChromeDriverManager().install())
            driver = webdriver.Chrome(service=service, options=options)
            
        return driver
    except Exception as e:
        st.error(f"Chrome起動エラー: {e}")
        return None

# --- 3. 解析・ダウンロード関数 ---
def get_file_size_mb(url):
    headers = {'User-Agent': 'Mozilla/5.0...', 'Referer': 'https://twitter.com/'}
    try:
        response = requests.head(url, headers=headers, timeout=3, allow_redirects=True)
        if 'Content-Length' in response.headers:
            return round(int(response.headers['Content-Length']) / (1024 * 1024), 1)
    except: return 0
    return 0

def download_to_server(url, filename_hint):
    """
    サーバー（Mac）に一時的にダウンロードし、そのパスを返す
    """
    safe_filename = re.sub(r'[\\/*?:"<>|]', "", filename_hint)[:30]
    timestamp = int(time.time())
    
    # 拡張子推定
    ext = ".mp4"
    if "." in url.split("/")[-1]:
        possible = "." + url.split("/")[-1].split(".")[-1]
        if len(possible) <= 5: ext = possible
        
    final_filename = f"{safe_filename}_{timestamp}{ext}"
    full_path = os.path.join(TEMP_DIR, final_filename)
    
    if os.path.exists(full_path): return full_path, final_filename

    headers = {'User-Agent': 'Mozilla/5.0...', 'Referer': 'https://twitter.com/'}
    
    try:
        with requests.get(url, headers=headers, stream=True, timeout=20) as r:
            r.raise_for_status()
            content_type = r.headers.get('Content-Type', '').lower()
            if 'text' in content_type or 'html' in content_type:
                return None, "Not a video"
            
            with open(full_path, 'wb') as f:
                for chunk in r.iter_content(chunk_size=8192): 
                    f.write(chunk)
        return full_path, final_filename
    except:
        # Fallback to yt-dlp
        ydl_opts = {'format': 'best', 'outtmpl': full_path, 'quiet': True}
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
            return full_path, final_filename
        except: return None, "Download failed"

# --- メイン画面 ---

# タブで表示切り替え（URL管理は見えないところに置いたり整理）
tab1, tab2 = st.tabs(["🔍 Search", "⚙️ Settings"])

with tab2:
    st.subheader("設定 & URL管理")
    saved_urls = load_saved_urls()
    
    col_set1, col_set2 = st.columns([3, 1])
    with col_set1:
        new_url_input = st.text_input("新規URL追加")
    with col_set2:
        st.write("")
        st.write("")
        if st.button("追加"):
            if new_url_input:
                save_new_url(new_url_input)
                st.success("追加しました")
                st.rerun()

    min_size_mb = st.number_input("最小サイズターゲット (MB)", min_value=10, value=150, step=10)
    max_check_limit = st.slider("最大チェック数", 10, 100, 30)

with tab1:
    # URL選択
    saved_urls = load_saved_urls()
    target_url = st.selectbox("ターゲットURLを選択", saved_urls)
    
    # セッション状態初期化
    if 'scan_results' not in st.session_state:
        st.session_state.scan_results = []
    
    # スキャン開始ボタン
    if st.button("🚀 動画をスキャン開始", type="primary", use_container_width=True):
        st.session_state.scan_results = [] # リセット
        
        status_text = st.empty()
        status_text.info("バックグラウンドでサイトを解析中...")
        progress_bar = st.progress(0)
        
        driver = setup_headless_driver()
        if not driver:
            st.error("ドライバ起動失敗")
            st.stop()
            
        try:
            driver.get(target_url)
            # スクロールして読み込み
            for _ in range(3):
                driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                time.sleep(1)
            
            soup = BeautifulSoup(driver.page_source, 'html.parser')
            candidate_map = {} # URL -> Thumbnail
            
            for a in soup.find_all('a', href=True):
                href = a['href']
                vid_found = None
                
                if '.mp4' in href: vid_found = href
                elif 'url=' in href:
                    try:
                        qs = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
                        if 'url' in qs:
                            decoded = qs['url'][0]
                            if '.mp4' in decoded: vid_found = decoded
                    except: pass
                
                if vid_found:
                    # サムネイル画像の取得
                    thumb = None
                    img = a.find('img')
                    if img and img.get('src'):
                        thumb = img['src']
                    
                    # 辞書に登録（サムネがあるほうを優先）
                    if vid_found not in candidate_map:
                        candidate_map[vid_found] = thumb
                    elif thumb: 
                        candidate_map[vid_found] = thumb
            
            # リスト（辞書）に変換
            url_entries = [{'url': u, 'thumb': t} for u, t in candidate_map.items()]
            url_entries = url_entries[:max_check_limit]
            
            status_text.info(f"{len(url_entries)} 件のリンクを発見。サイズフィルタリング中...")
            
            temp_results = []
            for i, entry in enumerate(url_entries):
                vid_url = entry['url']
                thumb_url = entry['thumb']
                
                if not vid_url.startswith('http'):
                    vid_url = 'https:' + vid_url if vid_url.startswith('//') else 'https://twimgdl.com/' + vid_url.lstrip('/')
                if thumb_url and thumb_url.startswith('//'):
                    thumb_url = 'https:' + thumb_url
                elif thumb_url and not thumb_url.startswith('http'):
                    thumb_url = 'https://twimgdl.com/' + thumb_url.lstrip('/')
                
                size = get_file_size_mb(vid_url)
                if size >= min_size_mb:
                    temp_results.append({'url': vid_url, 'size': size, 'thumb': thumb_url})
                
                progress_bar.progress((i + 1) / len(url_entries))
            
            temp_results.sort(key=lambda x: x['size'], reverse=True)
            st.session_state.scan_results = temp_results
            status_text.success(f"完了！ {len(temp_results)} 件見つかりました。")
            
        except Exception as e:
            st.error(f"エラー発生: {e}")
        finally:
            driver.quit()

    # 結果表示とダウンロード
    if st.session_state.scan_results:
        st.write("---")
        for i, vid in enumerate(st.session_state.scan_results):
            with st.container():
                # レイアウト: サムネ + 情報
                c1, c2 = st.columns([1, 2])
                with c1:
                    if vid.get('thumb'):
                        st.image(vid['thumb'], use_container_width=True)
                    else:
                        st.write("No Image")
                
                with c2:
                    st.markdown(f"**🎥 {vid['size']} MB**")
    
                    col_btn1, col_btn2 = st.columns([1, 1])
                    
                    # ユニークキー
                    dl_btn_key = f"dl_srv_{i}_{vid['url'][:10]}"
                    
                    if col_btn1.button("📥 準備", key=dl_btn_key):
                        with st.spinner("DL中..."):
                            path, name = download_to_server(vid['url'], f"vid_{i}")
                            if path:
                                st.session_state[f"ready_{i}"] = path
                                st.session_state[f"name_{i}"] = name
                                st.success("OK")
                            else:
                                st.error("失敗")
                    
                    # 保存ボタン（準備ができたら有効化）
                    if f"ready_{i}" in st.session_state:
                        file_path = st.session_state[f"ready_{i}"]
                        file_name = st.session_state[f"name_{i}"]
                        try:
                            with open(file_path, "rb") as fp:
                                col_btn2.download_button(
                                    label="💾 保存",
                                    data=fp,
                                    file_name=file_name,
                                    mime="video/mp4",
                                    key=f"dl_usr_{i}"
                                )
                        except: pass
                
            st.divider()
    elif 'scan_results' in st.session_state:
        st.info("条件に合う動画は見つかりませんでした。")
