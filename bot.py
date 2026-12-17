import discord
from discord.ext import commands, tasks
import asyncio
import html
import json
import random
import re
import shutil
import time
import unicodedata
import urllib.request
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import logging
import os
import sys
import traceback
from flask import Flask

try:
    sys.stdout.reconfigure(line_buffering=True)
    sys.stderr.reconfigure(line_buffering=True)
except Exception:
    pass
from threading import Thread
import yt_dlp

# --- CẤU HÌNH MÚI GIỜ VIỆT NAM (UTC+7) ---
VN_TZ = timezone(timedelta(hours=7))

# --- CẤU HÌNH WEB SERVER CHO RENDER & UPTIMEROBOT ---
app = Flask('')

bot_last_error = "Không có"

@app.route('/')
@app.route('/health')
def home():
    try:
        if bot.is_ready() and bot.user:
            ping_ms = round(bot.latency * 1000) if bot.latency else 0
            return (
                f"Bot Security Pro & Music ONLINE | User: {bot.user} | "
                f"Servers: {len(bot.guilds)} | Ping: {ping_ms}ms | Last error: {bot_last_error}",
                200,
            )
    except Exception:
        pass
    return f"Bot Security Pro & Music CONNECTING... | Last error: {bot_last_error}", 200

def run_web():
    port = int(os.environ.get("PORT", 10000))
    app.run(host='0.0.0.0', port=port, use_reloader=False, threaded=True)

def keep_alive():
    t = Thread(target=run_web, daemon=True)
    t.start()

# --- CẤU HÌNH FFMPEG & YT-DLP ---
FFMPEG_EXECUTABLE = shutil.which("ffmpeg")
if not FFMPEG_EXECUTABLE:
    try:
        import imageio_ffmpeg
        FFMPEG_EXECUTABLE = imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        FFMPEG_EXECUTABLE = "ffmpeg"

COOKIE_FILE_PATH = None
env_cookies = os.getenv("YOUTUBE_COOKIES")
if env_cookies and env_cookies.strip():
    COOKIE_FILE_PATH = "/tmp/yt_cookies.txt"
    with open(COOKIE_FILE_PATH, "w", encoding="utf-8") as f:
        f.write(env_cookies.strip())
elif os.path.exists("cookies.txt"):
    COOKIE_FILE_PATH = "cookies.txt"

BROWSER_USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36"

BASE_YTDL_OPTIONS = {
    "format": "bestaudio[protocol!*=m3u8][protocol!=m3u8_native]/bestaudio/best",
    "quiet": True,
    "no_warnings": True,
    "ignoreerrors": True,
    "skip_download": True,
    "default_search": "ytsearch",
    "source_address": "0.0.0.0",
    "http_headers": {
        "User-Agent": BROWSER_USER_AGENT
    },
    "extractor_args": {
        "youtube": {
            "player_client": ["ios", "android_vr", "tv", "web"]
        }
    },
}
if COOKIE_FILE_PATH:
    BASE_YTDL_OPTIONS["cookiefile"] = COOKIE_FILE_PATH

YTDL_PLAYLIST_OPTIONS = {
    **BASE_YTDL_OPTIONS,
    "noplaylist": False,
    "extract_flat": "in_playlist",
    "playlistend": 50,
}

YTDL_SINGLE_OPTIONS = {
    **BASE_YTDL_OPTIONS,
    "ignoreerrors": False,
    "noplaylist": True,
}

ytdl_playlist = yt_dlp.YoutubeDL(YTDL_PLAYLIST_OPTIONS)
ytdl_single = yt_dlp.YoutubeDL(YTDL_SINGLE_OPTIONS)

MUSIC_URL_REGEX = re.compile(
    r"(https?://(?:www\.|m\.|music\.|open\.|on\.)?(?:youtube\.com|youtu\.be|soundcloud\.com|spotify\.com|spotify\.link)/[^\s>]+)",
    re.IGNORECASE
)

BUSY_ROOM_MSG = (
    "Bot hiện đang hoạt động ở Room Call khác rồi, nếu bạn cần mượn bot để đảm bảo an ninh Room Call & phát nhạc "
    "thì hãy xin QUẢN TRỊ VIÊN để mượn bot nhé!"
)

# --- CẤU HÌNH BOT ---
TOKEN = os.getenv("DISCORD_TOKEN")

WELCOME_CHANNEL_ID = 1379468628549963899
GOODBYE_CHANNEL_ID = 1449415666233774102
SECURITY_LOG_CHANNEL_ID = None  # NÊN điền trực tiếp ID kênh log vào đây để không mất khi Render restart
LIST_MUSIC_CHANNEL_ID = 1536034205799284746
MEMBER_COUNT_CHANNEL_ID = 1535272439079243857

# --- CẤU HÌNH MIỄN NHIỄM & QUYỀN ĐIỀU PHỐI BOT ROOM ---
IMMUNE_ROLE_NAMES = {
    "CREATOR",
    "V-VIP",
    "QUẢN TRỊ VIÊN",
    "MEMBER INF",
    "BÉ NGOAN INF",
    "SERVER BOOSTER",
    "KIỂM DUYỆT VIÊN",
    "NGƯỜI PHÁN XỬ INF",
}

BOT_CALL_CONTROL_ROLES = {"QUẢN TRỊ VIÊN", "CREATOR", "KIỂM DUYỆT VIÊN"}


def _normalize_role_text(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text or "")).strip().lower()


IMMUNE_ROLE_NAMES_LOWER = {_normalize_role_text(name) for name in IMMUNE_ROLE_NAMES}
BOT_CALL_CONTROL_ROLES_LOWER = {_normalize_role_text(name) for name in BOT_CALL_CONTROL_ROLES}

MILD_BAD_WORDS = [
    # Từ khóa cũ của bạn
    "đm", "sv", "dm", "đkm", "dkm", "vcl", "vl", "cc", "cl", "địt", "dit", "ngu", "dốt", "óc thú", "óc",
    "cặc", "cak", "lồn", "lon", "buồi", "buoi", "đéo", "deo", "vãi lồn",
    "óc chó", "oc cho", "súc vật", "suc vat", "con chó", "ngu vcl", "mẹ mày", "loạn luân", "loan luan",
    "bố mày", "fuck", "shit", "bitch", "asshole", "bastard", "dick", "pussy",

    # Chửi thề, viết tắt, teencode & lách luật tiếng Việt
    "đmm", "dmm", "đcm", "dcm", "đcmm", "dcmm", "dkmm", "clm", "cmm", "cmnr", "vkl", "vcc", "đếch", "dech",
    "djt", "d1t", "l0n", "loz", "lìn", "c4c", "cẹc", "bu0i", "đm mày", "đcm mày",
    "đĩ", "con đĩ", "thằng đĩ", "cave", "phò", "đồ chó", "chó chết", "chó đẻ", "cho de", "chó má", "cho ma",
    "súc sinh", "suc sinh", "đồ súc sinh", "lũ súc vật", "bọn súc vật", "thứ súc vật",
    "mất dạy", "mat day", "thứ mất dạy", "vô học", "vo hoc", "vô văn hóa", "vo van hoa", "thất học", "that hoc",
    "rác rưởi", "rac ruoi", "thứ rác", "rẻ rách", "re rach", "cặn bã", "can ba", "đồ cặn bã", "lũ cặn bã",
    "đần độn", "dan don", "đồ đần", "ngu đần", "ngu bẩm sinh", "não tàn", "nao tan", "não phẳng", "nao phang",
    "bại não", "bai nao", "thiểu năng", "thieu nang", "ngáo đá", "ngao da", "não tôm",
    "trẻ trâu", "tre trau", "sửu nhi", "suu nhi", "thằng ranh", "con ranh",
    "bố láo", "bo lao", "láo toét", "lao toet", "láo lồn", "ngáo lồn", "ngao lon",
    "xạo lồn", "xao lon", "xàm lồn", "xam lon", "hãm lồn", "ham lon",
    "nứng", "nứng cặc", "nứng lồn", "bú cu", "bu cu", "bú cặc", "bu cac", "ngậm cặc", "ngậm lồn",
    "mút cặc", "mut cac", "liếm lồn", "liem lon", "bú bòi", "bú dái", "liếm dái",
    "chịch", "chich", "xoạc", "xoac", "thủ dâm", "dâm đãng", "biến thái", "bệnh hoạn",
    "đụ", "đụ má", "du ma", "đụ mẹ", "du me", "đụ cả lò", "địt cả lò", "địt con mẹ", "dit con me",
    "địt mẹ", "dit me", "địt cụ", "dit cu", "địt bà", "dit ba", "lồn mẹ", "lon me",
    "đầu buồi", "dau buoi", "đầu cặc", "dau cac", "như lồn", "như cặc", "như cc", "như cl", "như đầu buồi",
    "mặt lồn", "mat lon", "mặt cặc", "mat cac", "mặt chó", "mat cho",
    "đồ ngu", "ngu học", "ngu ngục", "ngu si", "ngu như chó", "ngu như bò", "đồ điên", "thằng điên", "con điên",
    "mẹ kiếp", "me kiep", "tiên sư", "tien su", "bố tiên sư", "mẹ tiên sư",
    "cha mày", "cha may", "cụ mày", "mả cha", "ma cha", "mả mẹ", "ma me", "cả họ nhà mày", "tổ sư", "to su",
    "khốn nạn", "khon nan", "đồ khốn", "thằng khốn", "con khốn", "đê tiện", "bỉ ổi", "hèn hạ",
    "cút đi", "cút mẹ", "cut me", "cút xéo", "cút xéo đi", "biến mẹ", "bien me", "biến đi", "chết mẹ", "chet me",
    "vãi cặc", "vai cac", "vãi cả lồn", "vãi cả cặc", "vãi cả đái", "vãi cứt", "ăn cứt", "an cut", "liếm đít",

    # Từ ngữ kích động war, công kích, khiêu khích, toxic
    "gáy đi", "gáy lên", "gáy to lên", "gáy mạnh lên", "gáy tiếp đi",
    "sủa đi", "sủa tiếp đi", "sủa nữa đi", "sủa to lên", "sủa hay lắm", "chó sủa",
    "cắn đi", "táp đi", "cay cú", "cay à", "cay lắm à", "non lắm", "gà vãi",
    "câm mồm", "cam mom", "câm mẹ mồm", "ngậm mồm", "ngậm họng",
    "phế vật", "phe vat", "đồ phế", "phế phẩm", "thứ bỏ đi",
    "rác server", "server rác", "sv rác", "biến khỏi server",
    "admin ngu", "ad ngu", "mod ngu", "bot ngu", "lũ ngu", "bọn ngu", "thứ ngu",
    "lũ chó", "bọn chó", "lũ chó đẻ", "bọn chó đẻ", "thằng hèn", "đồ hèn", "thằng hèn nhát",
    "bú fame", "bu fame", "bú liếm", "bú đít", "chó săn",
    "nhục như chó", "nhục nhã", "sống chật đất", "phí oxy", "tốn oxy", "tắt thở đi",

    # Chửi thề / toxic tiếng Anh
    "fucker", "fucking", "motherfucker", "fck", "fuk", "fucc", "sh1t", "b1tch",
    "bullshit", "son of a bitch", "dickhead", "cock", "cocksucker", "twat", "wanker",
    "prick", "dipshit", "jackass", "asswipe", "scumbag", "cunt", "whore", "slut",
    "retard", "retarded", "idiot", "moron", "dumbass", "pathetic", "degenerate",
    "dogwater", "stfu", "gtfo", "sybau", "wtf",
]

SEVERE_BAD_WORDS = [
    # Từ khóa cũ của bạn
    "hiếp dâm", "giết người", "tự tử đi", "ấu dâm", "cp link",
    "free nitro", "claim nitro", "steam gift free", "airdrop crypto",
    "nigger", "nigga", "kys", "kill yourself",

    # Đe dọa bạo lực, phá hoại server, lừa đảo nặng (Ban vĩnh viễn ngay)
    "cưỡng hiếp", "giết cả nhà", "chém chết", "đâm chết", "chết đi cho rồi",
    "nhảy lầu đi", "treo cổ đi", "child porn", "doxx", "leak info",
    "đánh sập server", "nuke server", "raid server", "ddos server",
    "free robux", "hack discord", "token grabber", "faggot", "go die",
]

SEVERE_PATTERNS = [
    r"(https?://)?(www\.)?(discord\.gg|discordapp\.com/invite|discord\.com/invite)/[a-zA-Z0-9-]+",
    r"https?://[^\s]*(nitro|steam-gift|free-robux|grabify|iplogger|dlscord|discorcl|stearnpowered|steamcornmunity)[^\s]*",
]

DANGEROUS_EXTENSIONS = (
    ".exe", ".bat", ".cmd", ".scr", ".vbs", ".ps1",
    ".jar", ".apk", ".msi", ".hta", ".lnk", ".pif", ".com"
)

# --- CẤU HÌNH NGƯỠNG AN NINH ---
SPAM_WINDOW_SECONDS = 5
MILD_SPAM_THRESHOLD = 6
SEVERE_SPAM_THRESHOLD = 10
DUPLICATE_LIMIT = 4
MASS_MENTION_LIMIT = 5

# Auto phát hiện spam tin nhắn quá nhanh (mọi kênh chat kể cả chat room call)
# Tăng cấp: Lần 1 = Block 10 phút | Lần 2 = Block 1 ngày | Lần 3 = BAN VĨNH VIỄN
FAST_SPAM_WINDOW_SECONDS = 3.0     # Cửa sổ kiểm tra gửi nhanh (giây)
FAST_SPAM_THRESHOLD = 5            # >= 5 tin nhắn bất kỳ trong 3 giây
AUTO_BURST_MSG_COUNT = 4           # >= 4 tin nhắn liên tiếp bắn cực nhanh
AUTO_BURST_MAX_SPAN_SECONDS = 1.4  # tổng thời gian từ tin 1 -> tin 4 <= 1.4s (auto/macro/copy-paste)
CROSS_CHANNEL_SPAM_WINDOW = 6.0    # Cửa sổ kiểm tra spam rải nhiều kênh / phòng call
CROSS_CHANNEL_SPAM_CHANNELS = 3    # >= 3 kênh khác nhau trong 6 giây

# Anti-Raid & Anti-Nuke
RAID_JOIN_THRESHOLD = 8
RAID_JOIN_WINDOW = 15
MIN_ACCOUNT_AGE_DAYS = 3
ANTI_NUKE_THRESHOLD = 3
ANTI_NUKE_WINDOW = 20

# An ninh Voice & Soundboard (Call)
SOUNDBOARD_SPAM_WINDOW = 10
SOUNDBOARD_SPAM_THRESHOLD = 3
VOICE_SPAM_WINDOW = 10
VOICE_SPAM_THRESHOLD = 4

intents = discord.Intents.default()
intents.members = True
intents.message_content = True
intents.voice_states = True

bot = commands.Bot(command_prefix="!", intents=intents, enable_debug_events=True)
bot._persistent_initialized = False

welcome_channels = {}
goodbye_channels = {}
log_channels = {}
list_music_channels = {}
member_count_channels = {}
raid_mode_guilds = {}

last_member_count_edit = {}      # {guild_id: datetime}
pending_member_count_tasks = {}  # {guild_id: asyncio.Task}

# Điều phối Voice Watcher, Hàng chờ & Lịch sử nhạc
manual_voice_room = {}               # {guild_id: channel_id}
manual_voice_paused = set()          # {guild_id}
music_queues = defaultdict(deque)      # {guild_id: deque([track_dict])}
music_history = defaultdict(lambda: deque(maxlen=30))
current_tracks = {}                  # {guild_id: track_dict}
last_music_text_channel = {}         # {guild_id: TextChannel/VoiceChannel}
skip_history_push = set()            # {guild_id}
manual_music_stopped = set()         # {guild_id}
stream_retry_counts = defaultdict(int)  # {guild_id: số lần tự nối lại bài đang phát}

STREAM_URL_MAX_AGE = 900  # 15 phút: tự làm mới link stream nếu đã giải mã quá lâu để tránh đứt ống pipe

# Bộ nhớ theo dõi & Chống lặp API (Anti-Rate-Limit)
user_msg_timestamps = defaultdict(lambda: deque(maxlen=25))
user_channel_timestamps = defaultdict(lambda: deque(maxlen=25))
user_recent_contents = defaultdict(lambda: deque(maxlen=10))
user_violations = defaultdict(int)
join_timestamps = defaultdict(lambda: deque(maxlen=30))
nuke_actions = defaultdict(lambda: deque(maxlen=15))

soundboard_spam = defaultdict(lambda: deque(maxlen=15))
voice_spam_actions = defaultdict(lambda: deque(maxlen=15))
voice_violations = defaultdict(int)

punishment_cooldown = {}
anti_nuke_cooldown = {}
voice_punish_cooldown = {}

# Điều phối Auto-Mute khi join phòng có Admin (3 role kiểm soát)
BOT_VOICE_EDIT_BYPASS = {}           # {(guild_id, user_id): timestamp}
AUTO_MUTE_SEMAPHORE = asyncio.Semaphore(3)


# ==========================================
# DỌN DẸP BỘ NHỚ ĐỊNH KỲ (TREO 24/24 KHÔNG TRÀN RAM)
# ==========================================

@tasks.loop(minutes=30)
async def cleanup_runtime_caches():
    now_dt = datetime.now(timezone.utc)
    now_ts = now_dt.timestamp()

    for key, ts in list(BOT_VOICE_EDIT_BYPASS.items()):
        if now_ts > ts + 60:
            BOT_VOICE_EDIT_BYPASS.pop(key, None)

    for cache_dict in (punishment_cooldown, anti_nuke_cooldown, voice_punish_cooldown):
        for key, dt in list(cache_dict.items()):
            if (now_dt - dt).total_seconds() > 600:
                cache_dict.pop(key, None)

    for dq_map, max_age in (
        (user_msg_timestamps, 120),
        (soundboard_spam, 120),
        (voice_spam_actions, 120),
        (join_timestamps, 300),
        (nuke_actions, 300),
    ):
        for key in list(dq_map.keys()):
            dq = dq_map[key]
            while dq and (now_dt - dq[0]).total_seconds() > max_age:
                dq.popleft()
            if not dq:
                dq_map.pop(key, None)

    for key in list(user_channel_timestamps.keys()):
        dq = user_channel_timestamps[key]
        while dq and (now_dt - dq[0][0]).total_seconds() > 120:
            dq.popleft()
        if not dq:
            user_channel_timestamps.pop(key, None)

    for key in list(user_recent_contents.keys()):
        dq = user_recent_contents[key]
        while dq and (now_dt - dq[0][0]).total_seconds() > 120:
            dq.popleft()
        if not dq:
            user_recent_contents.pop(key, None)


# ==========================================
# HÀM AUTO CẬP NHẬT SỐ THÀNH VIÊN (MEMBERS COUNT)
# ==========================================

def find_member_count_channel(guild: discord.Guild):
    cid = member_count_channels.get(guild.id, MEMBER_COUNT_CHANNEL_ID)
    if cid:
        ch = guild.get_channel(cid)
        if ch:
            return ch

    for vc in guild.voice_channels:
        norm = unicodedata.normalize("NFKC", vc.name).strip().lower()
        if norm.startswith("members:"):
            return vc
    return None


async def update_member_count_channel(guild: discord.Guild, force: bool = False):
    ch = find_member_count_channel(guild)
    if not ch:
        return

    count = guild.member_count if guild.member_count is not None else len(guild.members)
    target_name = f"Members: {count}"
    if ch.name == target_name:
        return

    now = datetime.now(timezone.utc)
    last_edit = last_member_count_edit.get(guild.id)

    # Discord giới hạn đổi tên kênh tối đa 2 lần / 10 phút -> giữ giãn cách 600s để tránh bị 429 Rate Limit
    if not force and last_edit and (now - last_edit).total_seconds() < 600:
        existing_task = pending_member_count_tasks.get(guild.id)
        if existing_task and not existing_task.done():
            return

        wait_seconds = 605 - (now - last_edit).total_seconds()

        async def _deferred_update():
            try:
                await asyncio.sleep(max(1, wait_seconds))
                await update_member_count_channel(guild, force=True)
            except asyncio.CancelledError:
                pass

        pending_member_count_tasks[guild.id] = asyncio.create_task(_deferred_update())
        return

    try:
        last_member_count_edit[guild.id] = now
        await ch.edit(name=target_name, reason="Auto cập nhật số thành viên")
    except discord.HTTPException as e:
        print(f"Tạm hoãn cập nhật kênh Members ở {guild.name} (tránh rate-limit): {e}")
    except Exception as e:
        print(f"Không thể cập nhật kênh Members ở {guild.name}: {e}")


# ==========================================
# HÀM HỖ TRỢ AN NINH & KIỂM TRA QUYỀN
# ==========================================

def _role_matches_any(role_name: str, target_set_lower: set) -> bool:
    norm = _normalize_role_text(role_name)
    if not norm:
        return False
    if norm in target_set_lower:
        return True
    return any(target in norm for target in target_set_lower)


def is_immune(member: discord.Member) -> bool:
    if not isinstance(member, discord.Member):
        return True
    if member.bot:
        return True
    if member.id == member.guild.owner_id:
        return True
    if member.guild_permissions.administrator or member.guild_permissions.manage_guild:
        return True
    return any(_role_matches_any(role.name, IMMUNE_ROLE_NAMES_LOWER) for role in member.roles)


def can_control_bot_room(member: discord.Member) -> bool:
    if not isinstance(member, discord.Member) or member.bot:
        return False
    if member.id == member.guild.owner_id:
        return True
    if member.guild_permissions.administrator:
        return True
    return any(_role_matches_any(r.name, BOT_CALL_CONTROL_ROLES_LOWER) for r in member.roles)


def has_room_admin_in_channel(channel) -> bool:
    """Chỉ True khi trong phòng có ít nhất 1 Admin cầm 3 role kiểm soát (QUẢN TRỊ VIÊN, CREATOR, KIỂM DUYỆT VIÊN)."""
    if not channel:
        return False
    return any((not m.bot) and can_control_bot_room(m) for m in channel.members)


def is_bot_busy_in_other_room(guild: discord.Guild, target_vc, actor: discord.Member) -> bool:
    vc = guild.voice_client
    if vc and vc.is_connected() and vc.channel and vc.channel != target_vc:
        if not can_control_bot_room(actor):
            return True
    return False


async def stop_music_on_room_change(guild: discord.Guild):
    gid = guild.id
    manual_music_stopped.add(gid)
    stream_retry_counts.pop(gid, None)
    music_queues[gid].clear()
    current_tracks.pop(gid, None)
    skip_history_push.add(gid)

    vc = guild.voice_client
    if vc and (vc.is_playing() or vc.is_paused()):
        vc.stop()


def is_raid_mode(guild_id: int) -> bool:
    status = raid_mode_guilds.get(guild_id)
    if status is True:
        return True
    if isinstance(status, datetime):
        if datetime.now(timezone.utc) < status:
            return True
        raid_mode_guilds.pop(guild_id, None)
    return False


def normalize_text(text: str):
    cleaned = re.sub(r"[\u200b-\u200f\u202a-\u202e\ufeff]", "", text)
    lowered = cleaned.lower()
    collapsed = re.sub(r"[.\-_*~`|]+", "", lowered)
    return lowered, collapsed


def has_zalgo_spam(text: str) -> bool:
    if len(text) < 20:
        return False
    combining_count = sum(1 for ch in text if unicodedata.category(ch).startswith("M"))
    return combining_count > 40 and (combining_count / len(text)) > 0.45


def has_spoofed_markdown_link(text: str) -> bool:
    matches = re.findall(r"\[([^\]]+)\]\((https?://[^\)]+)\)", text, re.IGNORECASE)
    for display_text, actual_url in matches:
        if re.search(r"[a-zA-Z0-9-]+\.[a-zA-Z]{2,}", display_text):
            display_domain = re.sub(r"^https?://(www\.)?", "", display_text.lower()).split("/")[0]
            actual_domain = re.sub(r"^https?://(www\.)?", "", actual_url.lower()).split("/")[0]
            if display_domain and actual_domain and display_domain != actual_domain:
                return True
    return False


async def send_security_log(guild: discord.Guild, embed: discord.Embed):
    channel_id = log_channels.get(guild.id, SECURITY_LOG_CHANNEL_ID)
    if channel_id:
        log_channel = guild.get_channel(channel_id)
        if log_channel:
            try:
                await log_channel.send(embed=embed)
            except Exception:
                pass


def check_message_violation(message: discord.Message, is_edit: bool = False):
    content = message.content or ""
    lowered, collapsed = normalize_text(content)
    guild_id = message.guild.id
    user_id = message.author.id
    key = (guild_id, user_id)
    now = datetime.now(timezone.utc)

    for att in message.attachments:
        if att.filename.lower().endswith(DANGEROUS_EXTENSIONS):
            return "severe", f"Gửi tệp tin có nguy cơ chứa mã độc (`{att.filename}`)"

    if has_spoofed_markdown_link(content):
        return "severe", "Gửi liên kết giả mạo tên miền (Phishing)"

    for pattern in SEVERE_PATTERNS:
        if re.search(pattern, lowered, re.IGNORECASE):
            return "severe", "Gửi liên kết mời server lạ hoặc liên kết lừa đảo/độc hại"

    for word in SEVERE_BAD_WORDS:
        pattern = rf"(?<!\w){re.escape(word)}(?!\w)"
        if re.search(pattern, lowered) or re.search(pattern, collapsed):
            return "severe", "Phát ngôn vi phạm nghiêm trọng tiêu chuẩn cộng đồng"

    if has_zalgo_spam(content):
        return "mild", "Gửi ký tự lỗi (Zalgo) gây giật lag kênh chat"

    if not is_edit:
        timestamps = user_msg_timestamps[key]
        timestamps.append(now)

        ch_events = user_channel_timestamps[key]
        ch_events.append((now, message.channel.id))

        # 1. Auto phát hiện bắn tin cực nhanh kiểu tool/macro/copy-paste liên tục (L1: 10p | L2: 1 ngày | L3: Ban)
        if len(timestamps) >= AUTO_BURST_MSG_COUNT:
            burst_slice = list(timestamps)[-AUTO_BURST_MSG_COUNT:]
            span = (burst_slice[-1] - burst_slice[0]).total_seconds()
            if span <= AUTO_BURST_MAX_SPAN_SECONDS:
                return "fast_spam", f"Spam auto/tốc độ cực nhanh ({AUTO_BURST_MSG_COUNT} tin/{span:.2f}s)"

        # 2. Nhắn/gửi quá nhanh (>= 5 tin bất kỳ trong vòng 3 giây -> L1: 10p | L2: 1 ngày | L3: Ban)
        recent_fast = [t for t in timestamps if (now - t).total_seconds() <= FAST_SPAM_WINDOW_SECONDS]
        if len(recent_fast) >= FAST_SPAM_THRESHOLD:
            return "fast_spam", f"Spam tin nhắn quá nhanh ({len(recent_fast)} tin/{FAST_SPAM_WINDOW_SECONDS:g}s)"

        # 3. Auto phát hiện spam rải nhiều kênh chat / phòng call khác nhau (L1: 10p | L2: 1 ngày | L3: Ban)
        recent_channels = {cid for t, cid in ch_events if (now - t).total_seconds() <= CROSS_CHANNEL_SPAM_WINDOW}
        if len(recent_channels) >= CROSS_CHANNEL_SPAM_CHANNELS:
            return "fast_spam", f"Spam đa kênh ({len(recent_channels)} kênh/{CROSS_CHANNEL_SPAM_WINDOW:g}s)"

        # 4. Ngưỡng spam tổng trong 5 giây
        recent_5s = [t for t in timestamps if (now - t).total_seconds() <= SPAM_WINDOW_SECONDS]
        if len(recent_5s) >= SEVERE_SPAM_THRESHOLD:
            return "severe", f"Spam tấn công tốc độ cao ({len(recent_5s)} tin/{SPAM_WINDOW_SECONDS}s)"
        if len(recent_5s) >= MILD_SPAM_THRESHOLD:
            return "mild", f"Spam tin nhắn liên tục ({len(recent_5s)} tin/{SPAM_WINDOW_SECONDS}s)"

        cleaned_content = content.strip().lower()
        if cleaned_content:
            recent_msgs = user_recent_contents[key]
            recent_msgs.append((now, cleaned_content))
            same_recent = [
                m for t, m in recent_msgs
                if (now - t).total_seconds() <= 15 and m == cleaned_content
            ]
            if len(same_recent) >= DUPLICATE_LIMIT:
                return "mild", f"Spam lặp lại cùng một nội dung ({len(same_recent)} lần)"

    total_mentions = len(message.mentions) + len(message.role_mentions)
    if total_mentions >= MASS_MENTION_LIMIT or message.mention_everyone:
        return "mild", "Spam đề cập (tag) quá nhiều thành viên hoặc @everyone/@here"

    if re.search(r"(.)\1{24,}", lowered):
        return "mild", "Spam ký tự lặp dài gây loãng kênh chat"

    for word in MILD_BAD_WORDS:
        pattern = rf"(?<!\w){re.escape(word)}(?!\w)"
        if re.search(pattern, lowered) or re.search(pattern, collapsed):
            return "mild", "Sử dụng từ ngữ thô tục / thiếu chuẩn mực"

    return None, None


async def apply_punishment(message: discord.Message, severity: str, reason: str):
    guild = message.guild
    member = message.author
    channel = message.channel
    key = (guild.id, member.id)
    now = datetime.now(timezone.utc)
    now_vn = datetime.now(VN_TZ).strftime("%d/%m/%Y lúc %H:%M:%S")

    try:
        await message.delete()
    except Exception:
        pass

    last_punish = punishment_cooldown.get(key)
    if last_punish and (now - last_punish).total_seconds() < 5:
        return
    punishment_cooldown[key] = now

    if "Spam" in reason:
        try:
            cutoff = now - timedelta(seconds=10)
            await channel.purge(
                limit=10,
                after=cutoff,
                check=lambda m: m.author.id == member.id and not m.author.bot
            )
        except Exception:
            pass

    if severity == "mild" and user_violations[key] == 0:
        user_violations[key] = 1
        try:
            await channel.send(
                f"{member.mention} Bình tĩnh đi nào! Nếu chat nữa sẽ bị Block 10 phút"
            )
        except Exception as e:
            print(f"Không thể gửi cảnh báo tại {channel}: {e}")

        warn_embed = discord.Embed(
            title="🛡️ HỆ THỐNG AN NINH MÁY CHỦ",
            description=(
                f"👤 **Thành viên:** {member.mention} (`{member.id}`)\n"
                f"📌 **Kênh:** {channel.mention}\n"
                f"⚠️ **Vi phạm:** {reason}\n"
                f"⚖️ **Xử lý:** 💬 **NHẮC NHỞ LẦN ĐẦU** (Chưa Block)"
            ),
            color=discord.Color.gold()
        )
        warn_embed.set_footer(text=f"Xử lý tự động • {now_vn}")
        await send_security_log(guild, warn_embed)
        return

    if guild.me.top_role <= member.top_role:
        return

    action_text = ""
    embed_color = discord.Color.orange()

    if severity == "severe":
        try:
            try:
                await member.send(
                    f"⛔ Bạn đã bị **BAN VĨNH VIỄN** khỏi máy chủ **{guild.name}**.\n"
                    f"• **Lý do:** {reason}\n"
                    f"• **Thời gian:** {now_vn}"
                )
            except Exception:
                pass

            await guild.ban(member, reason=f"[Auto-Security] {reason}", delete_message_seconds=3600)
            action_text = "🔨 **BAN VĨNH VIỄN** khỏi máy chủ"
            embed_color = discord.Color.dark_red()
            user_violations.pop(key, None)
            user_msg_timestamps.pop(key, None)
            user_channel_timestamps.pop(key, None)
            user_recent_contents.pop(key, None)
        except Exception as e:
            print(f"Không thể ban {member}: {e}")
            return
    else:
        if severity == "fast_spam":
            user_msg_timestamps.pop(key, None)
            user_channel_timestamps.pop(key, None)
            if user_violations[key] < 2:
                user_violations[key] = 2
            else:
                user_violations[key] += 1
        else:
            user_violations[key] += 1
        count = user_violations[key]

        if count == 2:
            duration = timedelta(minutes=10)
            duration_label = "10 phút"
            action_text = "🔇 **BLOCK (MUTE) 10 PHÚT** (Lần thứ 1)"
            embed_color = discord.Color.orange()
        elif count == 3:
            duration = timedelta(days=1)
            duration_label = "1 ngày (24 giờ)"
            action_text = "🔇 **BLOCK (MUTE) 1 NGÀY** (Lần thứ 2)"
            embed_color = discord.Color.red()
        else:
            try:
                try:
                    await member.send(
                        f"⛔ Bạn đã bị **BAN VĨNH VIỄN** khỏi máy chủ **{guild.name}** do tái phạm nhiều lần.\n"
                        f"• **Lý do cuối:** {reason}\n"
                        f"• **Thời gian:** {now_vn}"
                    )
                except Exception:
                    pass

                await guild.ban(member, reason=f"[Auto-Security] Tái phạm lần {count}: {reason}", delete_message_seconds=3600)
                action_text = "🔨 **BAN VĨNH VIỄN** (Tái phạm lần thứ 3)"
                embed_color = discord.Color.dark_red()
                user_violations.pop(key, None)
                user_msg_timestamps.pop(key, None)
                user_channel_timestamps.pop(key, None)
                user_recent_contents.pop(key, None)
            except Exception as e:
                print(f"Không thể ban {member}: {e}")
                return
            duration = None

        if duration is not None:
            try:
                await member.timeout(duration, reason=f"[Auto-Security] {reason} (Vi phạm mức {count})")
                try:
                    await member.send(
                        f"⚠️ Bạn đã bị **BLOCK (MUTE) {duration_label}** tại máy chủ **{guild.name}**.\n"
                        f"• **Lý do:** {reason}\n"
                        f"• **Lưu ý:** Nếu tiếp tục tái phạm sẽ bị tăng thời gian Block lên 1 ngày hoặc Ban vĩnh viễn.\n"
                        f"• **Thời gian:** {now_vn}"
                    )
                except Exception:
                    pass
            except Exception as e:
                print(f"Không thể mute {member}: {e}")
                return

    warn_embed = discord.Embed(
        title="🛡️ HỆ THỐNG AN NINH MÁY CHỦ",
        description=(
            f"👤 **Thành viên:** {member.mention} (`{member.id}`)\n"
            f"📌 **Kênh:** {channel.mention}\n"
            f"⚠️ **Vi phạm:** {reason}\n"
            f"⚖️ **Hình phạt:** {action_text}"
        ),
        color=embed_color
    )
    warn_embed.set_footer(text=f"Xử lý tự động • {now_vn}")

    try:
        await channel.send(embed=warn_embed)
    except Exception:
        pass

    await send_security_log(guild, warn_embed)


# ==========================================
# HỆ THỐNG AUTO-MUTE & NÚT ĐIỀU KHIỂN MIC PHÒNG ADMIN (PERSISTENT 24/7)
# ==========================================

class VoiceAutoMuteControlView(discord.ui.View):
    """View tạo nút Mở/Khóa mic; việc xử lý bấm nút chạy qua on_interaction nên hoạt động vĩnh viễn kể cả sau khi bot restart."""
    def __init__(self, target_id: int, channel_id: int, is_muted: bool = True):
        super().__init__(timeout=None)
        custom_id = f"automute_toggle:{channel_id}:{target_id}"
        if is_muted:
            btn = discord.ui.Button(
                label="Mở mute mic",
                emoji="🔊",
                style=discord.ButtonStyle.success,
                custom_id=custom_id
            )
        else:
            btn = discord.ui.Button(
                label="Mute mic lại",
                emoji="🔇",
                style=discord.ButtonStyle.danger,
                custom_id=custom_id
            )
        self.add_item(btn)


async def handle_automute_button_interaction(interaction: discord.Interaction, custom_id: str):
    parts = custom_id.split(":")
    if len(parts) < 3:
        return

    try:
        channel_id = int(parts[1])
        target_id = int(parts[2])
    except ValueError:
        await interaction.response.send_message("❌ Dữ liệu nút không hợp lệ.", ephemeral=True)
        return

    guild = interaction.guild
    if not guild:
        return

    actor = guild.get_member(interaction.user.id) or interaction.user
    if not isinstance(actor, discord.Member):
        try:
            actor = await guild.fetch_member(interaction.user.id)
        except Exception:
            actor = None

    if not actor or not can_control_bot_room(actor):
        await interaction.response.send_message(
            "❌ Chỉ **QUẢN TRỊ VIÊN**, **CREATOR** hoặc **KIỂM DUYỆT VIÊN** mới có quyền bấm nút mở / khóa mic này!",
            ephemeral=True
        )
        return

    target = guild.get_member(target_id)
    if target is None:
        try:
            target = await guild.fetch_member(target_id)
        except Exception:
            target = None

    if not target or not target.voice or not target.voice.channel:
        await interaction.response.send_message(
            "⚠️ Thành viên này hiện không còn ở trong Room Call.",
            ephemeral=True
        )
        return

    if guild.me.top_role <= target.top_role:
        await interaction.response.send_message(
            "❌ Bot không thể chỉnh mic thành viên có Role cao hơn hoặc bằng bot.",
            ephemeral=True
        )
        return

    new_mute_state = not bool(target.voice.mute)
    BOT_VOICE_EDIT_BYPASS[(guild.id, target.id)] = datetime.now(timezone.utc).timestamp() + 4.0

    try:
        await target.edit(
            mute=new_mute_state,
            reason=f"{'Mute mic lại' if new_mute_state else 'Mở mute mic'} bởi {actor}"
        )
    except discord.Forbidden:
        await interaction.response.send_message(
            "❌ Bot thiếu quyền `Mute Members` để chỉnh mic thành viên này.",
            ephemeral=True
        )
        return
    except Exception as e:
        await interaction.response.send_message(f"❌ Lỗi khi thao tác mic: `{e}`", ephemeral=True)
        return

    new_view = VoiceAutoMuteControlView(
        target_id=target.id,
        channel_id=target.voice.channel.id if target.voice.channel else channel_id,
        is_muted=new_mute_state
    )

    if new_mute_state:
        content = (
            f"🔇 {actor.mention} đã **mute mic lại** người dùng {target.mention}.\n"
            f"Bấm nút bên dưới nếu muốn mở lại mic:"
        )
    else:
        content = (
            f"🔊 {actor.mention} đã **mở mute mic** cho người dùng {target.mention}.\n"
            f"Nếu cần khóa lại mic của {target.mention}, bấm nút bên dưới:"
        )

    await interaction.response.edit_message(content=content, view=new_view)


@bot.event
async def on_interaction(interaction: discord.Interaction):
    if interaction.type == discord.InteractionType.component:
        custom_id = (interaction.data or {}).get("custom_id", "")
        if isinstance(custom_id, str) and custom_id.startswith("automute_toggle:"):
            try:
                await handle_automute_button_interaction(interaction, custom_id)
            except Exception as e:
                print(f"Lỗi xử lý nút automute_toggle: {e}")
                if not interaction.response.is_done():
                    try:
                        await interaction.response.send_message("❌ Có lỗi xảy ra khi thao tác nút mic.", ephemeral=True)
                    except Exception:
                        pass


async def auto_mute_on_join(member: discord.Member, target_channel):
    guild = member.guild
    async with AUTO_MUTE_SEMAPHORE:
        if not member.voice or member.voice.channel != target_channel:
            return

        vc = guild.voice_client
        if not vc or not vc.is_connected() or vc.channel != target_channel:
            return

        if not has_room_admin_in_channel(target_channel):
            return

        if guild.me.top_role <= member.top_role:
            return

        try:
            if not member.voice.mute:
                BOT_VOICE_EDIT_BYPASS[(guild.id, member.id)] = datetime.now(timezone.utc).timestamp() + 4.0
                await member.edit(
                    mute=True,
                    reason="[Auto-Voice-Security] Tự động mute mic khi vào phòng call có Admin"
                )
        except Exception as e:
            print(f"Không thể auto-mute {member}: {e}")
            return

        try:
            view = VoiceAutoMuteControlView(
                target_id=member.id,
                channel_id=target_channel.id,
                is_muted=True
            )
            await target_channel.send(
                content=(
                    f"🔇 Đã tự động **mute mic** người dùng {member.mention} khi tham gia phòng call.\n"
                    f"*(Chỉ **QUẢN TRỊ VIÊN**, **CREATOR** hoặc **KIỂM DUYỆT VIÊN** mới có quyền bấm nút mở/khóa mic bên dưới)*"
                ),
                view=view
            )
        except Exception as e:
            print(f"Không thể gửi thông báo auto-mute trong {target_channel.name}: {e}")

        await asyncio.sleep(0.25)


# ==========================================
# HỆ THỐNG PHÁT NHẠC TỰ ĐỘNG, PLAYLIST & KÊNH LIST MUSIC
# ==========================================

class PrebufferedFFmpegOpusAudio(discord.FFmpegOpusAudio):
    """Nạp sẵn vài khung Opus đầu trước khi VoiceClient bắt đầu đếm giờ để tránh lỗi tua nhanh đoạn đầu."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._prebuffered = deque()

    def prepare(self, frames: int = 3):
        for _ in range(frames):
            data = super().read()
            if not data:
                break
            self._prebuffered.append(data)

    def read(self) -> bytes:
        if self._prebuffered:
            return self._prebuffered.popleft()
        return super().read()


def find_list_music_channel(guild: discord.Guild):
    cid = list_music_channels.get(guild.id, LIST_MUSIC_CHANNEL_ID)
    if cid:
        ch = guild.get_channel(cid)
        if ch:
            return ch

    for ch in guild.text_channels:
        norm_name = unicodedata.normalize("NFKC", ch.name).lower()
        if "list" in norm_name and "music" in norm_name:
            return ch
    return None


def _build_label_from_msg(msg: discord.Message, url: str) -> tuple:
    """Tạo tên hiển thị ngắn gọn cho Dropdown từ Embed của Discord hoặc đường dẫn."""
    source_name = "Link Nhạc"
    lower_u = url.lower()
    if "soundcloud.com" in lower_u:
        source_name = "SoundCloud"
    elif "youtube.com" in lower_u or "youtu.be" in lower_u:
        source_name = "YouTube"
    elif "spotify.com" in lower_u or "spotify.link" in lower_u:
        source_name = "Spotify"

    if msg.embeds and msg.embeds[0].title:
        title = msg.embeds[0].title.strip()
        return title[:95], f"Nguồn: {source_name}"

    slug = url.split("?")[0].rstrip("/").split("/")[-1].replace("-", " ").replace("_", " ").strip()
    if slug and len(slug) > 2:
        return slug.title()[:95], f"Nguồn: {source_name}"
    return f"Bài hát {source_name}", url[:95]


async def collect_list_music_menu_items(list_channel: discord.TextChannel) -> list:
    """Lấy danh sách nhanh các link nhạc trong kênh List Music để hiển thị Dropdown."""
    items = []
    seen = set()
    async for msg in list_channel.history(limit=100, oldest_first=True):
        if msg.author.bot:
            continue
        for match in MUSIC_URL_REGEX.findall(msg.content or ""):
            clean_match = match.rstrip(").,;")
            if clean_match not in seen:
                seen.add(clean_match)
                label, desc = _build_label_from_msg(msg, clean_match)
                items.append({
                    "label": label,
                    "description": desc,
                    "url": clean_match,
                })
    return items


async def collect_list_music_tracks(list_channel: discord.TextChannel, requester: discord.Member, notify_channel) -> list:
    urls = []
    seen = set()

    async for msg in list_channel.history(limit=200, oldest_first=True):
        if msg.author.bot:
            continue
        for match in MUSIC_URL_REGEX.findall(msg.content or ""):
            clean_match = match.rstrip(").,;")
            if clean_match not in seen:
                seen.add(clean_match)
                urls.append(clean_match)

    tracks = []
    for url in urls:
        lower_url = url.lower()
        if "/sets/" in lower_url or "list=" in lower_url or "/playlist" in lower_url:
            try:
                expanded = await asyncio.to_thread(extract_tracks_fast, url)
                for t in expanded:
                    t["requester"] = requester
                    t["text_channel"] = notify_channel
                    t["from_list_music"] = True
                    tracks.append(t)
                continue
            except Exception:
                pass

        tracks.append({
            "title": "Bài hát trong List Music",
            "stream_url": None,
            "webpage_url": url,
            "duration": 0,
            "requester": requester,
            "text_channel": notify_channel,
            "from_list_music": True,
        })

    return tracks


async def start_single_or_playlist_from_list(guild: discord.Guild, voice_channel, notify_channel, requester: discord.Member, url: str, fallback_title: str = ""):
    """Phát 1 bài (hoặc playlist) được chọn trực tiếp từ Dropdown của List Music."""
    if is_bot_busy_in_other_room(guild, voice_channel, requester):
        await notify_channel.send(BUSY_ROOM_MSG)
        return

    manual_voice_paused.discard(guild.id)
    voice_client = guild.voice_client
    try:
        if voice_client and voice_client.is_connected():
            if voice_client.channel != voice_channel:
                await stop_music_on_room_change(guild)
                await voice_client.move_to(voice_channel)
                manual_voice_room[guild.id] = voice_channel.id
        else:
            voice_client = await voice_channel.connect(self_mute=False, self_deaf=False)
            manual_voice_room[guild.id] = voice_channel.id
    except Exception as e:
        await notify_channel.send(f"❌ Bot không thể vào phòng call: `{e}`")
        return

    try:
        tracks = await asyncio.to_thread(extract_tracks_fast, url)
    except Exception as e:
        await notify_channel.send(f"❌ Không thể phát bài hát đã chọn: `{e}`")
        return

    for t in tracks:
        if t.get("title") in ("Bài hát trong danh sách", "Bài hát không rõ tên", "Bài hát từ YouTube") and fallback_title:
            t["title"] = fallback_title
        t["requester"] = requester
        t["text_channel"] = notify_channel
        t["from_list_music"] = True

    manual_music_stopped.discard(guild.id)
    stream_retry_counts.pop(guild.id, None)
    last_music_text_channel[guild.id] = notify_channel

    for t in reversed(tracks):
        music_queues[guild.id].appendleft(t)

    if len(tracks) > 1:
        await notify_channel.send(f"📋 Đã nạp **{len(tracks)} bài hát** từ mục bạn chọn để phát ngay!")

    if voice_client.is_playing() or voice_client.is_paused():
        skip_history_push.add(guild.id)
        voice_client.stop()
    else:
        await play_next_in_queue(guild)


async def start_list_music_playback(guild: discord.Guild, voice_channel, notify_channel, requester: discord.Member, shuffle_mode: bool):
    if is_bot_busy_in_other_room(guild, voice_channel, requester):
        await notify_channel.send(BUSY_ROOM_MSG)
        return

    list_channel = find_list_music_channel(guild)
    if not list_channel:
        await notify_channel.send("❌ Không tìm thấy kênh **List Music** (hãy dùng `!setlistmusic` tại kênh lưu nhạc).")
        return

    tracks = await collect_list_music_tracks(list_channel, requester, notify_channel)
    if not tracks:
        await notify_channel.send(f"📭 Kênh {list_channel.mention} hiện chưa có link nhạc nào.")
        return

    if shuffle_mode:
        random.shuffle(tracks)
        mode_text = "🔀 **Ngẫu nhiên (Random)**"
    else:
        mode_text = "📋 **Theo thứ tự (Trên → Dưới)**"

    manual_voice_paused.discard(guild.id)
    voice_client = guild.voice_client
    try:
        if voice_client and voice_client.is_connected():
            if voice_client.channel != voice_channel:
                await stop_music_on_room_change(guild)
                await voice_client.move_to(voice_channel)
                manual_voice_room[guild.id] = voice_channel.id
        else:
            voice_client = await voice_channel.connect(self_mute=False, self_deaf=False)
            manual_voice_room[guild.id] = voice_channel.id
    except Exception as e:
        await notify_channel.send(f"❌ Bot không thể vào phòng call: `{e}`")
        return

    manual_music_stopped.discard(guild.id)
    stream_retry_counts.pop(guild.id, None)
    music_queues[guild.id].clear()
    music_queues[guild.id].extend(tracks)
    last_music_text_channel[guild.id] = notify_channel

    await notify_channel.send(
        f"🎶 Đã nạp **{len(tracks)} bài hát** từ {list_channel.mention} • Chế độ: {mode_text}"
    )

    if voice_client.is_playing() or voice_client.is_paused():
        skip_history_push.add(guild.id)
        voice_client.stop()
    else:
        await play_next_in_queue(guild)


class ListMusicSelect(discord.ui.Select):
    def __init__(self, menu_items: list):
        self.menu_items = menu_items[:25]
        options = [
            discord.SelectOption(
                label=f"{idx + 1}. {item['label']}"[:100],
                value=str(idx),
                description=item["description"][:100],
                emoji="🎵"
            )
            for idx, item in enumerate(self.menu_items)
        ]
        super().__init__(
            placeholder="🎵 Chọn nhanh 1 bản nhạc trong List Music để phát...",
            min_values=1,
            max_values=1,
            options=options,
            row=0
        )

    async def callback(self, interaction: discord.Interaction):
        vc = interaction.guild.voice_client
        target_vc = None
        if interaction.user.voice and interaction.user.voice.channel:
            target_vc = interaction.user.voice.channel
        elif vc and vc.is_connected():
            target_vc = vc.channel

        if not target_vc:
            await interaction.response.send_message("❌ Bạn cần vào một phòng call trước khi phát nhạc!", ephemeral=True)
            return

        if is_bot_busy_in_other_room(interaction.guild, target_vc, interaction.user):
            await interaction.response.send_message(BUSY_ROOM_MSG, ephemeral=False)
            return

        idx = int(self.values[0])
        chosen = self.menu_items[idx]
        await interaction.response.defer()
        await start_single_or_playlist_from_list(
            interaction.guild,
            target_vc,
            interaction.channel,
            interaction.user,
            chosen["url"],
            chosen["label"]
        )


class ListMusicPromptView(discord.ui.View):
    def __init__(self, menu_items: list = None, show_cancel: bool = False):
        super().__init__(timeout=300)
        if menu_items:
            self.add_item(ListMusicSelect(menu_items))
        if not show_cancel:
            self.remove_item(self.cancel_btn)

    async def _resolve_target_vc(self, interaction: discord.Interaction):
        vc = interaction.guild.voice_client
        target_vc = None
        if interaction.user.voice and interaction.user.voice.channel:
            target_vc = interaction.user.voice.channel
        elif vc and vc.is_connected():
            target_vc = vc.channel

        if not target_vc:
            await interaction.response.send_message("❌ Bạn cần vào một phòng call trước khi phát nhạc!", ephemeral=True)
            return None

        if is_bot_busy_in_other_room(interaction.guild, target_vc, interaction.user):
            await interaction.response.send_message(BUSY_ROOM_MSG, ephemeral=False)
            return None

        return target_vc

    @discord.ui.button(label="🔀 Phát Random (List Music)", style=discord.ButtonStyle.primary, row=1)
    async def play_random_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        target_vc = await self._resolve_target_vc(interaction)
        if not target_vc:
            return
        await interaction.response.defer()
        for child in self.children:
            child.disabled = True
        try:
            await interaction.message.edit(view=self)
        except Exception:
            pass
        await start_list_music_playback(interaction.guild, target_vc, interaction.channel, interaction.user, shuffle_mode=True)

    @discord.ui.button(label="📋 Phát theo thứ tự (Trên → Dưới)", style=discord.ButtonStyle.success, row=1)
    async def play_order_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        target_vc = await self._resolve_target_vc(interaction)
        if not target_vc:
            return
        await interaction.response.defer()
        for child in self.children:
            child.disabled = True
        try:
            await interaction.message.edit(view=self)
        except Exception:
            pass
        await start_list_music_playback(interaction.guild, target_vc, interaction.channel, interaction.user, shuffle_mode=False)

    @discord.ui.button(label="❌ Không", style=discord.ButtonStyle.secondary, row=1)
    async def cancel_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(content="👌 Đã bỏ qua phát nhạc từ kênh List Music.", embed=None, view=None)


class MusicControlView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    async def _check_music_control(self, interaction: discord.Interaction) -> bool:
        guild = interaction.guild
        if not guild:
            return False

        vc = guild.voice_client
        if not vc or not vc.is_connected():
            await interaction.response.send_message("ℹ️ Bot hiện không phát nhạc trong phòng call nào.", ephemeral=True)
            return False

        member = guild.get_member(interaction.user.id) or interaction.user
        if not isinstance(member, discord.Member):
            try:
                member = await guild.fetch_member(interaction.user.id)
            except Exception:
                member = None

        if not member:
            await interaction.response.send_message("❌ Không xác định được thông tin thành viên.", ephemeral=True)
            return False

        is_admin_controller = can_control_bot_room(member)

        if not is_admin_controller:
            if not member.voice or member.voice.channel != vc.channel:
                await interaction.response.send_message("❌ Bạn cần ở trong cùng phòng call với bot để điều khiển nhạc!", ephemeral=True)
                return False
            curr_track = current_tracks.get(guild.id)
            requester = curr_track.get("requester") if curr_track else None
            if requester and requester.id == member.id:
                return True

            if requester:
                await interaction.response.send_message(
                    f"❌ Chỉ {requester.mention} (người yêu cầu phát nhạc) hoặc **QUẢN TRỊ VIÊN**, **CREATOR**, **KIỂM DUYỆT VIÊN** mới có quyền điều khiển các nút này!",
                    ephemeral=True
                )
            else:
                await interaction.response.send_message(
                    "❌ Chỉ người yêu cầu phát nhạc hoặc **QUẢN TRỊ VIÊN**, **CREATOR**, **KIỂM DUYỆT VIÊN** mới có quyền điều khiển các nút này!",
                    ephemeral=True
                )
            return False

        if member.voice and member.voice.channel and member.voice.channel != vc.channel:
            await interaction.response.send_message(
                f"❌ Bot đang phát ở phòng **{vc.channel.name}**. Bạn cần vào cùng phòng hoặc ngắt kết nối khỏi phòng khác để điều khiển!",
                ephemeral=True
            )
            return False

        return True

    @discord.ui.button(label="⏮️ Phát lại bài trước", style=discord.ButtonStyle.secondary, custom_id="btn_music_prev", row=0)
    async def prev_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._check_music_control(interaction):
            return
        gid = interaction.guild.id
        if not music_history[gid]:
            await interaction.response.send_message("ℹ️ Chưa có bài hát trước đó để phát lại.", ephemeral=True)
            return

        prev_track = music_history[gid].pop()
        prev_track.pop("seek_seconds", None)
        curr_track = current_tracks.get(gid)
        if curr_track:
            curr_track.pop("seek_seconds", None)
            music_queues[gid].appendleft(curr_track)
        music_queues[gid].appendleft(prev_track)
        skip_history_push.add(gid)
        stream_retry_counts.pop(gid, None)

        vc = interaction.guild.voice_client
        await interaction.response.send_message(f"⏮️ {interaction.user.mention} đã chọn phát lại bài trước: **{prev_track['title']}**")
        if vc.is_playing() or vc.is_paused():
            vc.stop()
        else:
            await play_next_in_queue(interaction.guild)

    @discord.ui.button(label="⏸️ Tạm dừng", style=discord.ButtonStyle.secondary, custom_id="btn_music_pause", row=0)
    async def pause_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._check_music_control(interaction):
            return
        vc = interaction.guild.voice_client
        if vc.is_playing():
            vc.pause()
            await interaction.response.send_message(f"⏸️ {interaction.user.mention} đã tạm dừng nhạc.")
        elif vc.is_paused():
            await interaction.response.send_message("ℹ️ Nhạc đang được tạm dừng rồi.", ephemeral=True)
        else:
            await interaction.response.send_message("ℹ️ Hiện không có bài nào đang phát.", ephemeral=True)

    @discord.ui.button(label="▶️ Tiếp tục", style=discord.ButtonStyle.success, custom_id="btn_music_resume", row=0)
    async def resume_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._check_music_control(interaction):
            return
        vc = interaction.guild.voice_client
        if vc.is_paused():
            vc.resume()
            await interaction.response.send_message(f"▶️ {interaction.user.mention} đã tiếp tục phát nhạc.")
        elif vc.is_playing():
            await interaction.response.send_message("ℹ️ Nhạc vẫn đang phát bình thường.", ephemeral=True)
        else:
            await interaction.response.send_message("ℹ️ Hiện không có bài nào trong hàng chờ.", ephemeral=True)

    @discord.ui.button(label="⏭️ Chuyển bài tiếp theo", style=discord.ButtonStyle.primary, custom_id="btn_music_skip", row=1)
    async def skip_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._check_music_control(interaction):
            return
        gid = interaction.guild.id
        skip_history_push.add(gid)
        stream_retry_counts.pop(gid, None)
        vc = interaction.guild.voice_client
        if vc.is_playing() or vc.is_paused():
            vc.stop()
            await interaction.response.send_message(f"⏭️ {interaction.user.mention} đã chuyển sang bài tiếp theo!")
        else:
            await interaction.response.send_message("ℹ️ Hiện không có bài hát nào để chuyển.", ephemeral=True)

    @discord.ui.button(label="⏹️ Dừng hẳn nhạc", style=discord.ButtonStyle.danger, custom_id="btn_music_stop", row=1)
    async def stop_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await self._check_music_control(interaction):
            return
        gid = interaction.guild.id
        manual_music_stopped.add(gid)
        stream_retry_counts.pop(gid, None)
        music_queues[gid].clear()
        current_tracks.pop(gid, None)
        vc = interaction.guild.voice_client
        if vc.is_playing() or vc.is_paused():
            vc.stop()
        try:
            await interaction.guild.change_voice_state(channel=vc.channel, self_mute=True, self_deaf=False)
        except Exception:
            pass
        await interaction.response.send_message(f"⏹️ {interaction.user.mention} đã **dừng hẳn nhạc** và xóa hàng chờ (bot vẫn ở lại canh an ninh phòng).")


def fetch_oembed_title(oembed_endpoint: str, target_url: str) -> str:
    req_url = f"{oembed_endpoint}?url={urllib.request.quote(target_url, safe='')}&format=json"
    req = urllib.request.Request(req_url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        return data.get("title", "").strip()


def fetch_spotify_search_query(url: str) -> tuple:
    """Trả về (resolved_url, search_query, display_title) cho link Spotify (hỗ trợ cả spotify.link)."""
    resolved_url = url
    html_text = ""
    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": BROWSER_USER_AGENT,
                "Accept-Language": "en-US,en;q=0.9",
            }
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            resolved_url = resp.geturl() or url
            html_text = resp.read(250000).decode("utf-8", errors="ignore")
    except Exception:
        pass

    title = ""
    try:
        title = fetch_oembed_title("https://open.spotify.com/oembed", resolved_url)
    except Exception:
        pass

    artist = ""
    if html_text:
        if not title:
            m_title = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']', html_text, re.IGNORECASE)
            if m_title:
                title = html.unescape(m_title.group(1)).strip()

        m_desc = re.search(r'<meta[^>]+property=["\']og:description["\'][^>]+content=["\']([^"\']+)["\']', html_text, re.IGNORECASE)
        if m_desc:
            desc = html.unescape(m_desc.group(1)).strip()
            if "·" in desc:
                first_part = desc.split("·")[0].strip()
                first_part = re.sub(r"^Listen to .*? on Spotify\.\s*", "", first_part, flags=re.IGNORECASE).strip()
                if first_part and first_part.lower() not in title.lower():
                    artist = first_part

    if not title and html_text:
        m_page = re.search(r"<title>(.*?)</title>", html_text, re.IGNORECASE | re.DOTALL)
        if m_page:
            raw_t = html.unescape(m_page.group(1)).strip()
            raw_t = re.sub(r"\s*\|\s*Spotify\s*$", "", raw_t, flags=re.IGNORECASE)
            title = raw_t.strip()

    query = f"{title} {artist}".strip() if artist else title
    return resolved_url, query, (title or query)


def fetch_youtube_title_fallback(url: str) -> str:
    """Lấy tiêu đề video YouTube qua oEmbed / noEmbed / HTML title khi yt-dlp bị chặn IP trên Render."""
    for endpoint in ("https://www.youtube.com/oembed", "https://noembed.com/embed"):
        try:
            t = fetch_oembed_title(endpoint, url)
            if t:
                return t
        except Exception:
            pass

    try:
        req = urllib.request.Request(
            url,
            headers={"User-Agent": BROWSER_USER_AGENT}
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            raw = resp.read(200000).decode("utf-8", errors="ignore")
            m = re.search(r"<title>(.*?)</title>", raw, re.IGNORECASE | re.DOTALL)
            if m:
                t = html.unescape(m.group(1)).strip()
                t = re.sub(r"\s*-\s*YouTube\s*$", "", t, flags=re.IGNORECASE).strip()
                if t and t.lower() != "youtube":
                    return t
    except Exception:
        pass
    return ""


def _pick_best_entry(entries: list) -> dict:
    valid = [e for e in (entries or []) if e and e.get("url")]
    if not valid:
        raise ValueError("Không tìm thấy nguồn phát hợp lệ (có thể bị DRM hoặc chặn bản quyền).")
    non_hls = [e for e in valid if ".m3u8" not in (e.get("url") or "")]
    return non_hls[0] if non_hls else valid[0]


def _ytdl_extract_valid(query_or_url: str, allow_skip_drm: bool = False) -> dict:
    """Trích xuất stream hợp lệ; hỗ trợ bỏ qua các kết quả SoundCloud Go+ bị DRM khi tìm kiếm nhiều kết quả."""
    if allow_skip_drm:
        search_opts = {**YTDL_SINGLE_OPTIONS, "ignoreerrors": True}
        with yt_dlp.YoutubeDL(search_opts) as ydl_search:
            info = ydl_search.extract_info(query_or_url, download=False)
    else:
        info = ytdl_single.extract_info(query_or_url, download=False)

    if not info:
        raise ValueError("Không có dữ liệu trả về.")

    if "entries" in info:
        info = _pick_best_entry(info.get("entries") or [])

    if not info.get("url"):
        raise ValueError("Thiếu đường dẫn stream âm thanh.")
    return info


def resolve_single_stream(url: str, fallback_title: str = "") -> dict:
    lower_url = url.lower()
    note = ""
    display_fallback = fallback_title

    if "spotify.com" in lower_url or "spotify.link" in lower_url:
        if fallback_title and fallback_title not in ("Đang tải từ Spotify...", "Bài hát trong List Music", "Bài hát từ Spotify"):
            search_query = fallback_title
            display_fallback = fallback_title
        else:
            _, search_query, display_title = fetch_spotify_search_query(url)
            display_fallback = display_title or fallback_title

        if not search_query:
            raise ValueError("Không thể đọc tên bài hát từ link Spotify này.")

        try:
            info = _ytdl_extract_valid(f"ytsearch3:{search_query}", allow_skip_drm=True)
        except Exception:
            info = _ytdl_extract_valid(f"scsearch5:{search_query}", allow_skip_drm=True)
            note = " (tìm qua SoundCloud)"
    elif "youtube.com" in lower_url or "youtu.be" in lower_url:
        try:
            info = _ytdl_extract_valid(url)
        except Exception as yt_err:
            title = fallback_title if (fallback_title and fallback_title not in ("Bài hát trong List Music", "Bài hát từ YouTube", "Bài hát không rõ tên")) else ""
            if not title:
                title = fetch_youtube_title_fallback(url)
            if not title:
                raise yt_err
            display_fallback = title
            info = _ytdl_extract_valid(f"scsearch5:{title}", allow_skip_drm=True)
            note = " (tự động phát từ SoundCloud)"
    else:
        info = _ytdl_extract_valid(url)

    return {
        "title": (info.get("title") or display_fallback or "Bài hát không rõ tên") + note,
        "stream_url": info["url"],
        "webpage_url": info.get("webpage_url", url),
        "duration": info.get("duration") or 0,
        "resolved_at": time.monotonic(),
    }


def extract_tracks_fast(url: str) -> list:
    lower_url = url.lower()

    if "spotify.com" in lower_url or "spotify.link" in lower_url:
        resolved_url, search_query, display_title = fetch_spotify_search_query(url)
        return [{
            "title": display_title or search_query or "Đang tải từ Spotify...",
            "stream_url": None,
            "webpage_url": resolved_url or url,
            "duration": 0,
        }]

    info = None
    try:
        info = ytdl_playlist.extract_info(url, download=False)
    except Exception:
        info = None

    if not info:
        if "youtube.com" in lower_url or "youtu.be" in lower_url:
            yt_title = fetch_youtube_title_fallback(url)
            if yt_title:
                return [{
                    "title": yt_title,
                    "stream_url": None,
                    "webpage_url": url,
                    "duration": 0,
                }]
            return [{
                "title": "Bài hát từ YouTube",
                "stream_url": None,
                "webpage_url": url,
                "duration": 0,
            }]
        raise ValueError("Không thể đọc dữ liệu từ đường dẫn này (hoặc bài hát bị DRM/chặn bản quyền).")

    if "entries" in info:
        tracks = []
        for entry in info["entries"]:
            if not entry:
                continue
            entry_url = entry.get("webpage_url") or entry.get("url")
            if not entry_url:
                continue
            if not entry_url.startswith("http"):
                entry_url = f"https://www.youtube.com/watch?v={entry_url}"
            tracks.append({
                "title": entry.get("title") or "Bài hát trong danh sách",
                "stream_url": None,
                "webpage_url": entry_url,
                "duration": entry.get("duration") or 0,
            })
        if not tracks:
            if "youtube.com" in lower_url or "youtu.be" in lower_url:
                yt_title = fetch_youtube_title_fallback(url)
                if yt_title:
                    return [{
                        "title": yt_title,
                        "stream_url": None,
                        "webpage_url": url,
                        "duration": 0,
                    }]
            raise ValueError("Danh sách phát không có bài hát khả dụng.")
        return tracks

    return [{
        "title": info.get("title", "Bài hát không rõ tên"),
        "stream_url": info.get("url"),
        "webpage_url": info.get("webpage_url", url),
        "duration": info.get("duration") or 0,
        "resolved_at": time.monotonic() if info.get("url") else 0,
    }]


def format_duration(seconds: int) -> str:
    if not seconds:
        return "Trực tiếp / Không rõ"
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def _is_stream_expired(track: dict) -> bool:
    if not track.get("stream_url"):
        return True
    resolved_at = track.get("resolved_at") or 0
    return (time.monotonic() - resolved_at) > STREAM_URL_MAX_AGE


async def prefetch_next_track(guild_id: int):
    queue = music_queues.get(guild_id)
    if not queue:
        return
    next_track = queue[0]
    if not _is_stream_expired(next_track) or next_track.get("_prefetching"):
        return
    next_track["_prefetching"] = True
    try:
        resolved = await asyncio.to_thread(
            resolve_single_stream,
            next_track["webpage_url"],
            next_track["title"]
        )
        next_track.update(resolved)
    except Exception:
        pass
    finally:
        next_track.pop("_prefetching", None)


async def play_next_in_queue(guild: discord.Guild):
    voice_client = guild.voice_client
    if not voice_client or not voice_client.is_connected():
        music_queues[guild.id].clear()
        current_tracks.pop(guild.id, None)
        stream_retry_counts.pop(guild.id, None)
        return

    last_played = current_tracks.get(guild.id)

    # Kiểm tra nếu bài vừa phát bị đứt stream giữa chừng (Broken pipe / rớt mạng) thì tự nối lại đúng đoạn đang phát
    if (
        last_played
        and guild.id not in skip_history_push
        and guild.id not in manual_music_stopped
        and last_played.get("duration", 0) > 30
        and last_played.get("started_at")
    ):
        base_seek = last_played.get("seek_seconds", 0)
        elapsed = base_seek + (time.monotonic() - last_played["started_at"])
        remaining = last_played["duration"] - elapsed
        if elapsed >= 5 and remaining > 12 and stream_retry_counts[guild.id] < 2:
            stream_retry_counts[guild.id] += 1
            retry_track = dict(last_played)
            retry_track["stream_url"] = None  # Ép lấy lại URL stream mới từ nguồn
            retry_track["seek_seconds"] = int(elapsed)
            retry_track["is_resume_retry"] = True
            current_tracks.pop(guild.id, None)
            music_queues[guild.id].appendleft(retry_track)
            print(f"[Music Auto-Recover] Phát hiện ngắt luồng giữa chừng '{retry_track['title']}' ở {int(elapsed)}s, đang nối lại...")
            await asyncio.sleep(1.0)
            await play_next_in_queue(guild)
            return

    stream_retry_counts.pop(guild.id, None)

    if guild.id in skip_history_push:
        skip_history_push.discard(guild.id)
    elif last_played:
        clean_hist = dict(last_played)
        clean_hist.pop("seek_seconds", None)
        clean_hist.pop("is_resume_retry", None)
        music_history[guild.id].append(clean_hist)

    while music_queues[guild.id]:
        track = music_queues[guild.id].popleft()

        if _is_stream_expired(track):
            try:
                resolved = await asyncio.to_thread(
                    resolve_single_stream,
                    track["webpage_url"],
                    track["title"]
                )
                track.update(resolved)
            except Exception as e:
                print(f"Bỏ qua bài lỗi ({track.get('webpage_url')}): {e}")
                try:
                    if track.get("text_channel") and not track.get("from_list_music"):
                        await track["text_channel"].send(f"⚠️ Không thể phát bài `{track.get('title') or track.get('webpage_url')}`: `{e}`")
                except Exception:
                    pass
                continue

        is_hls = ".m3u8" in track["stream_url"]
        seek_sec = int(track.get("seek_seconds") or 0)
        seek_flag = f" -ss {seek_sec}" if seek_sec > 0 else ""

        # -loglevel fatal ẩn hoàn toàn thông báo "Broken pipe" vô hại của FFmpeg khi đóng pipe
        # -rw_timeout 15000000 (15s) giúp FFmpeg nhận diện nghẽn mạng để tự reconnect thay vì treo chết luồng
        if is_hls:
            before_opts = f'-nostdin -loglevel fatal -rw_timeout 15000000 -user_agent "{BROWSER_USER_AGENT}"{seek_flag}'
        else:
            before_opts = (
                f'-nostdin -loglevel fatal -rw_timeout 15000000 -user_agent "{BROWSER_USER_AGENT}" '
                f'-reconnect 1 -reconnect_streamed 1 -reconnect_on_network_error 1 -reconnect_delay_max 5{seek_flag}'
            )

        source = PrebufferedFFmpegOpusAudio(
            track["stream_url"],
            executable=FFMPEG_EXECUTABLE,
            bitrate=64,
            before_options=before_opts,
            options="-vn -fflags +discardcorrupt -af volume=0.8"
        )

        # Nạp sẵn 3 khung Opus đầu trước khi VoiceClient.play() bắt đầu đồng hồ pacing
        await asyncio.to_thread(source.prepare, 3)

        if not voice_client.is_connected():
            try:
                source.cleanup()
            except Exception:
                pass
            music_queues[guild.id].clear()
            current_tracks.pop(guild.id, None)
            return

        if not source._prebuffered:
            try:
                source.cleanup()
            except Exception:
                pass
            print(f"Bỏ qua bài không có dữ liệu âm thanh / bị 403 ({track.get('webpage_url')})")
            try:
                if track.get("text_channel") and not track.get("from_list_music"):
                    await track["text_channel"].send(f"⚠️ Nguồn phát bài **{track.get('title')}** bị chặn (403/DRM), bot đang tự bỏ qua.")
            except Exception:
                pass
            continue

        track["started_at"] = time.monotonic()
        is_resume_retry = bool(track.pop("is_resume_retry", False))
        current_tracks[guild.id] = track

        try:
            await guild.change_voice_state(channel=voice_client.channel, self_mute=False, self_deaf=False)
        except Exception:
            pass

        def after_playing(error, _src=source):
            try:
                _src.cleanup()
            except Exception:
                pass
            if error:
                print(f"Lỗi phát nhạc ở {guild.name}: {error}")
            asyncio.run_coroutine_threadsafe(play_next_in_queue(guild), bot.loop)

        voice_client.play(source, after=after_playing)

        if not is_resume_retry:
            embed = discord.Embed(
                title="🎵 ĐANG PHÁT NHẠC",
                description=(
                    f"**[{track['title']}]({track['webpage_url']})**\n"
                    f"⏱️ Thời lượng: `{format_duration(track['duration'])}` • "
                    f"📋 Còn lại: `{len(music_queues[guild.id])} bài` • Yêu cầu bởi {track['requester'].mention}"
                ),
                color=discord.Color.green()
            )
            try:
                await track["text_channel"].send(embed=embed, view=MusicControlView())
            except Exception:
                pass

        if music_queues[guild.id]:
            asyncio.create_task(prefetch_next_track(guild.id))
        return

    current_tracks.pop(guild.id, None)
    try:
        await guild.change_voice_state(channel=voice_client.channel, self_mute=True, self_deaf=False)
    except Exception:
        pass

    if guild.id in manual_music_stopped:
        manual_music_stopped.discard(guild.id)
        return

    notify_ch = last_music_text_channel.get(guild.id) or (last_played.get("text_channel") if last_played else None)
    list_ch = find_list_music_channel(guild)
    has_humans = voice_client.channel and any(not m.bot for m in voice_client.channel.members)

    if notify_ch and list_ch and has_humans and last_played and not last_played.get("from_list_music"):
        menu_items = await collect_list_music_menu_items(list_ch)
        if menu_items:
            prompt_embed = discord.Embed(
                title="🎶 ĐÃ PHÁT XONG NHẠC TRONG HÀNG CHỜ",
                description=f"Bạn có muốn phát tiếp bộ nhạc sưu tầm trong kênh {list_ch.mention} không?",
                color=discord.Color.blurple()
            )
            try:
                await notify_ch.send(embed=prompt_embed, view=ListMusicPromptView(menu_items=menu_items, show_cancel=True))
            except Exception:
                pass


async def handle_music_link(message: discord.Message, url: str):
    guild = message.guild
    target_vc = message.channel
    clean_url = url.rstrip(").,;")

    if is_bot_busy_in_other_room(guild, target_vc, message.author):
        await message.channel.send(BUSY_ROOM_MSG)
        return

    manual_voice_paused.discard(guild.id)
    voice_client = guild.voice_client
    try:
        if voice_client and voice_client.is_connected():
            if voice_client.channel != target_vc:
                await stop_music_on_room_change(guild)
                await voice_client.move_to(target_vc)
                manual_voice_room[guild.id] = target_vc.id
        else:
            voice_client = await target_vc.connect(self_mute=False, self_deaf=False)
            manual_voice_room[guild.id] = target_vc.id
    except Exception as e:
        await message.channel.send(f"❌ Bot không thể vào phòng call để phát nhạc: `{e}`")
        return

    manual_music_stopped.discard(guild.id)
    last_music_text_channel[guild.id] = message.channel

    try:
        tracks = await asyncio.to_thread(extract_tracks_fast, clean_url)
    except Exception as e:
        await message.channel.send(f"❌ Không thể phát link nhạc này: `{e}`")
        return

    for t in tracks:
        t["requester"] = message.author
        t["text_channel"] = message.channel
        t["from_list_music"] = False
        music_queues[guild.id].append(t)

    if len(tracks) > 1:
        await message.channel.send(f"📋 Đã tự động nhận danh sách **{len(tracks)} bài hát** vào hàng chờ!")

    if voice_client.is_playing() or voice_client.is_paused():
        if len(tracks) == 1:
            await message.channel.send(
                f"➕ Đã thêm vào hàng chờ (#{len(music_queues[guild.id])}): **{tracks[0]['title']}**"
            )
        asyncio.create_task(prefetch_next_track(guild.id))
    else:
        await play_next_in_queue(guild)


# ==========================================
# HỆ THỐNG AN NINH VOICE & SOUNDBOARD 24/7
# ==========================================

async def manage_voice_watcher(guild: discord.Guild):
    if guild.id in manual_voice_paused:
        return

    voice_client = guild.voice_client

    if voice_client and voice_client.is_connected() and voice_client.channel:
        if any(not m.bot for m in voice_client.channel.members):
            return
        await stop_music_on_room_change(guild)

    pinned_id = manual_voice_room.get(guild.id)
    if pinned_id:
        pinned_ch = guild.get_channel(pinned_id)
        if pinned_ch and any(not m.bot for m in pinned_ch.members):
            if voice_client and voice_client.is_connected() and voice_client.channel == pinned_ch:
                return
        else:
            manual_voice_room.pop(guild.id, None)

    member_count_ch = find_member_count_channel(guild)
    active_rooms = [
        vc for vc in guild.voice_channels
        if vc != member_count_ch and any(not m.bot for m in vc.members)
    ]

    if not active_rooms:
        if voice_client and voice_client.is_connected():
            try:
                await voice_client.disconnect(force=True)
            except Exception:
                pass
        return

    target_room = max(active_rooms, key=lambda c: sum(1 for m in c.members if not m.bot))

    if voice_client and voice_client.is_connected():
        if voice_client.channel != target_room:
            try:
                await stop_music_on_room_change(guild)
                await voice_client.move_to(target_room)
                await guild.change_voice_state(channel=target_room, self_mute=True, self_deaf=False)
            except Exception:
                pass
    else:
        try:
            await target_room.connect(self_mute=True, self_deaf=False)
        except Exception as e:
            print(f"Không thể vào voice {target_room.name}: {e}")


async def punish_voice_spammer(member: discord.Member, reason: str, source_channel_id: int = 0):
    guild = member.guild
    key = (guild.id, member.id)
    now = datetime.now(timezone.utc)
    now_vn = datetime.now(VN_TZ).strftime("%d/%m/%Y lúc %H:%M:%S")

    last_vp = voice_punish_cooldown.get(key)
    if last_vp and (now - last_vp).total_seconds() < 5:
        return
    voice_punish_cooldown[key] = now

    if guild.me.top_role <= member.top_role:
        print(f"Không thể xử lý {member}: Role bot thấp hơn hoặc bằng role thành viên.")
        return

    voice_channel = (
        member.voice.channel
        if (member.voice and member.voice.channel)
        else (guild.get_channel(source_channel_id) if source_channel_id else None)
    )
    room_name = voice_channel.name if voice_channel else "Phòng call"

    try:
        if member.voice and member.voice.channel:
            BOT_VOICE_EDIT_BYPASS[key] = now.timestamp() + 5.0
            await member.edit(mute=True, deafen=True, reason=f"[Voice-Security] {reason}")
            await member.move_to(None, reason=f"[Voice-Security] {reason}")
    except Exception as e:
        print(f"Lỗi mute/kick voice {member}: {e}")

    voice_violations[key] += 1
    count = voice_violations[key]

    if count == 1:
        duration = timedelta(minutes=5)
        duration_label = "5 phút"
    else:
        duration = timedelta(weeks=1)
        duration_label = "1 tuần (7 ngày)"

    try:
        await member.timeout(duration, reason=f"[Voice-Security] {reason} (Lần {count})")
        try:
            await member.send(
                f"🔇 Bạn đã bị **MUTE MIC, MUTE LOA, KICK KHỎI PHÒNG CALL** và **HẠN CHẾ {duration_label}** tại **{guild.name}**.\n"
                f"• **Lý do:** {reason}\n"
                f"• **Vi phạm lần:** {count} (Lần 1: 5 phút | Lần 2: 1 tuần)\n"
                f"• **Thời gian:** {now_vn}"
            )
        except Exception:
            pass
    except Exception as e:
        print(f"Không thể timeout voice spammer {member}: {e}")

    log_embed = discord.Embed(
        title="🎙️ XỬ LÝ SPAM ÂM THANH / PHÒNG CALL",
        description=(
            f"👤 **Thành viên:** {member.mention} (`{member.id}`)\n"
            f"🔊 **Phòng call:** `{room_name}`\n"
            f"⚠️ **Vi phạm:** {reason}\n"
            f"⚖️ **Hình phạt:** Mute Mic + Mute Loa + Kick Call & **Hạn chế {duration_label}** (Lần {count})"
        ),
        color=discord.Color.red() if count == 1 else discord.Color.dark_red()
    )
    log_embed.set_footer(text=f"Voice Security 24/7 • {now_vn}")

    if voice_channel:
        try:
            await voice_channel.send(
                content=f"🚫 Đã xử lý {member.mention} vì **{reason}** — bot đã kick khỏi phòng call và hạn chế **{duration_label}**!",
                embed=log_embed
            )
        except Exception as e:
            print(f"Không thể gửi thông báo xử lý voice vào {room_name}: {e}")

    await send_security_log(guild, log_embed)


async def _process_soundboard_event(data: dict):
    try:
        guild_id = int(data.get("guild_id") or 0)
        user_id = int(data.get("user_id") or 0)
        channel_id = int(data.get("channel_id") or 0)
    except (TypeError, ValueError):
        return

    guild = bot.get_guild(guild_id)
    if not guild or not user_id:
        return

    member = guild.get_member(user_id)
    if member is None:
        try:
            member = await guild.fetch_member(user_id)
        except Exception:
            return

    if not member or member.bot or is_immune(member):
        return

    now = datetime.now(timezone.utc)
    key = (guild_id, user_id)
    soundboard_spam[key].append(now)

    recent = [t for t in soundboard_spam[key] if (now - t).total_seconds() <= SOUNDBOARD_SPAM_WINDOW]
    print(f"[Soundboard] {member} phát âm thanh ({len(recent)}/{SOUNDBOARD_SPAM_THRESHOLD})")

    if len(recent) >= SOUNDBOARD_SPAM_THRESHOLD:
        soundboard_spam[key].clear()
        await punish_voice_spammer(
            member,
            f"Spam âm thanh Soundboard liên tục ({len(recent)} lần/{SOUNDBOARD_SPAM_WINDOW}s)",
            source_channel_id=channel_id
        )


@bot.event
async def on_socket_raw_receive(msg):
    if isinstance(msg, bytes):
        if b"VOICE_CHANNEL_EFFECT_SEND" not in msg:
            return
        try:
            msg = msg.decode("utf-8", errors="ignore")
        except Exception:
            return
    elif not isinstance(msg, str) or "VOICE_CHANNEL_EFFECT_SEND" not in msg:
        return

    try:
        payload = json.loads(msg)
    except Exception:
        return

    if payload.get("t") != "VOICE_CHANNEL_EFFECT_SEND":
        return

    data = payload.get("d") or {}
    if data.get("sound_id") is None:
        return

    asyncio.create_task(_process_soundboard_event(data))


@bot.event
async def on_voice_state_update(member: discord.Member, before: discord.VoiceState, after: discord.VoiceState):
    if not member.guild:
        return

    if member.id == bot.user.id:
        if before.channel is not None and after.channel != before.channel:
            await stop_music_on_room_change(member.guild)
        return

    await manage_voice_watcher(member.guild)

    if member.bot or is_immune(member) or after.channel is None:
        return

    if before.channel != after.channel:
        vc = member.guild.voice_client
        if vc and vc.is_connected() and vc.channel == after.channel and has_room_admin_in_channel(after.channel):
            asyncio.create_task(auto_mute_on_join(member, after.channel))

    bypass_until = BOT_VOICE_EDIT_BYPASS.get((member.guild.id, member.id), 0.0)
    if datetime.now(timezone.utc).timestamp() < bypass_until:
        return

    is_suspicious_event = (
        before.channel != after.channel
        or before.self_mute != after.self_mute
        or before.self_deaf != after.self_deaf
        or before.self_stream != after.self_stream
        or before.self_video != after.self_video
    )
    if not is_suspicious_event:
        return

    now = datetime.now(timezone.utc)
    key = (member.guild.id, member.id)
    voice_spam_actions[key].append(now)

    recent = [t for t in voice_spam_actions[key] if (now - t).total_seconds() <= VOICE_SPAM_WINDOW]
    if len(recent) >= VOICE_SPAM_THRESHOLD:
        voice_spam_actions[key].clear()
        await punish_voice_spammer(
            member,
            f"Spam vào/ra phòng call hoặc bật/tắt mic liên tục ({len(recent)} lần/{VOICE_SPAM_WINDOW}s)"
        )


# ==========================================
# HỆ THỐNG ANTI-NUKE (CHỐNG PHÁ HOẠI NỘI BỘ)
# ==========================================

async def handle_anti_nuke(guild: discord.Guild, action_type: discord.AuditLogAction, label: str):
    try:
        async for entry in guild.audit_logs(limit=1, action=action_type):
            actor = entry.user
            if not actor or actor.id == bot.user.id or actor.id == guild.owner_id:
                return

            now = datetime.now(timezone.utc)
            key = (guild.id, actor.id)
            nuke_actions[key].append(now)
            recent = [t for t in nuke_actions[key] if (now - t).total_seconds() <= ANTI_NUKE_WINDOW]

            if len(recent) >= ANTI_NUKE_THRESHOLD:
                last_nuke = anti_nuke_cooldown.get(key)
                if last_nuke and (now - last_nuke).total_seconds() < 15:
                    return
                anti_nuke_cooldown[key] = now

                member = guild.get_member(actor.id)
                action_taken = "Đã gửi cảnh báo khẩn cấp"
                if member and guild.me.top_role > member.top_role:
                    dangerous_roles = [
                        r for r in member.roles
                        if r != guild.default_role and (
                            r.permissions.administrator
                            or r.permissions.manage_channels
                            or r.permissions.manage_roles
                            or r.permissions.ban_members
                            or r.permissions.kick_members
                        )
                    ]
                    try:
                        if dangerous_roles:
                            await member.remove_roles(*dangerous_roles, reason="[Anti-Nuke] Phá hoại hàng loạt")
                        await member.timeout(timedelta(days=1), reason="[Anti-Nuke] Nghi vấn phá hoại server")
                        action_taken = "Đã TƯỚC QUYỀN QUẢN TRỊ & MUTE 1 NGÀY"
                    except Exception:
                        pass

                now_vn = datetime.now(VN_TZ).strftime("%d/%m/%Y lúc %H:%M:%S")
                alert_embed = discord.Embed(
                    title="🚨 CẢNH BÁO ANTI-NUKE KHẨN CẤP",
                    description=(
                        f"👤 **Đối tượng:** {actor.mention} (`{actor.id}`)\n"
                        f"⚠️ **Hành vi:** {label} liên tục ({len(recent)} lần trong {ANTI_NUKE_WINDOW}s)\n"
                        f"🛡️ **Xử lý:** {action_taken}"
                    ),
                    color=discord.Color.dark_red()
                )
                alert_embed.set_footer(text=f"Anti-Nuke • {now_vn}")
                await send_security_log(guild, alert_embed)
    except Exception:
        pass


@bot.event
async def on_guild_channel_delete(channel):
    await handle_anti_nuke(channel.guild, discord.AuditLogAction.channel_delete, "Xóa kênh hàng loạt")


@bot.event
async def on_guild_role_delete(role):
    await handle_anti_nuke(role.guild, discord.AuditLogAction.role_delete, "Xóa Role hàng loạt")


@bot.event
async def on_member_ban(guild, user):
    await handle_anti_nuke(guild, discord.AuditLogAction.ban, "Ban thành viên hàng loạt")


@bot.event
async def on_webhooks_update(channel):
    guild = channel.guild
    try:
        async for entry in guild.audit_logs(limit=1, action=discord.AuditLogAction.webhook_create):
            actor = entry.user
            if actor and actor.id != bot.user.id and actor.id != guild.owner_id:
                now_vn = datetime.now(VN_TZ).strftime("%d/%m/%Y lúc %H:%M:%S")
                embed = discord.Embed(
                    title="⚠️ PHÁT HIỆN TẠO WEBHOOK MỚI",
                    description=(
                        f"👤 **Người tạo:** {actor.mention} (`{actor.id}`)\n"
                        f"📌 **Kênh:** {channel.mention}\n"
                        f"🕒 **Thời gian:** {now_vn}"
                    ),
                    color=discord.Color.gold()
                )
                await send_security_log(guild, embed)
    except Exception:
        pass


# ==========================================
# SỰ KIỆN BOT, XỬ LÝ LỖI TOÀN CỤC & KIỂM DUYỆT
# ==========================================

reconnect_attempt = 0

@bot.event
async def on_ready():
    global reconnect_attempt, bot_last_error
    reconnect_attempt = 0
    bot_last_error = "Không có"
    print(f"Bot An Ninh Cấp Cao & Phát Nhạc đã đăng nhập: {bot.user}")
    if not bot._persistent_initialized:
        bot._persistent_initialized = True
        bot.add_view(MusicControlView())
        if not cleanup_runtime_caches.is_running():
            cleanup_runtime_caches.start()

    for guild in bot.guilds:
        await update_member_count_channel(guild, force=False)
        await manage_voice_watcher(guild)


@bot.event
async def on_error(event_method, *args, **kwargs):
    print(f"[Bot Error] Lỗi tại sự kiện {event_method}:")
    traceback.print_exc()


@bot.event
async def on_command_error(ctx, error):
    if isinstance(error, commands.CommandNotFound):
        return
    if isinstance(error, commands.MissingPermissions):
        await ctx.send("❌ Bạn không đủ quyền để sử dụng lệnh này.")
        return
    if isinstance(error, commands.BotMissingPermissions):
        await ctx.send("❌ Bot đang thiếu quyền trên server để thực hiện lệnh này.")
        return
    if isinstance(error, commands.MissingRequiredArgument):
        await ctx.send("⚠️ Thiếu tham số cho lệnh. Hãy kiểm tra lại cú pháp.")
        return
    print(f"[Command Error] {ctx.command}: {error}")


@bot.event
async def on_message(message: discord.Message):
    if message.guild is None or message.author.bot:
        return

    if isinstance(message.author, discord.Member) and not is_immune(message.author):
        severity, reason = check_message_violation(message)
        if severity:
            await apply_punishment(message, severity, reason)
            return

    if isinstance(message.channel, (discord.VoiceChannel, discord.StageChannel)):
        if not message.content.startswith("!"):
            match = MUSIC_URL_REGEX.search(message.content or "")
            if match:
                await handle_music_link(message, match.group(1))
                return

    await bot.process_commands(message)


@bot.event
async def on_message_edit(before: discord.Message, after: discord.Message):
    if after.guild is None or after.author.bot:
        return
    if before.content == after.content and before.attachments == after.attachments:
        return

    if isinstance(after.author, discord.Member) and not is_immune(after.author):
        severity, reason = check_message_violation(after, is_edit=True)
        if severity:
            await apply_punishment(after, severity, f"{reason} (qua chỉnh sửa tin nhắn)")


# ==========================================
# LỆNH PHÁT NHẠC, LIST MUSIC & QUẢN TRỊ AN NINH
# ==========================================

@bot.command(name="setmembercount")
@commands.has_permissions(administrator=True)
async def set_member_count(ctx, channel: discord.VoiceChannel = None):
    target = channel or find_member_count_channel(ctx.guild)
    if not target:
        await ctx.send("❌ Hãy truyền kênh thoại vào lệnh, ví dụ: `!setmembercount #Members: 268` hoặc truyền ID kênh.")
        return
    member_count_channels[ctx.guild.id] = target.id
    await update_member_count_channel(ctx.guild, force=True)
    await ctx.send(f"✅ Đã đặt kênh **{target.name}** làm kênh đếm thành viên trực tiếp!")


@bot.command(name="updatemembers")
@commands.has_permissions(administrator=True)
async def force_update_members(ctx):
    await update_member_count_channel(ctx.guild, force=True)
    await ctx.send("✅ Đã cập nhật lại số thành viên!")


@bot.command(name="list")
async def play_list_music(ctx):
    if ctx.author.voice and ctx.author.voice.channel:
        if is_bot_busy_in_other_room(ctx.guild, ctx.author.voice.channel, ctx.author):
            await ctx.send(BUSY_ROOM_MSG)
            return

    list_ch = find_list_music_channel(ctx.guild)
    if not list_ch:
        await ctx.send("❌ Không tìm thấy kênh **List Music**! Hãy dùng lệnh `!setlistmusic` tại kênh chứa link nhạc.")
        return

    menu_items = await collect_list_music_menu_items(list_ch)
    if not menu_items:
        await ctx.send(f"📭 Kênh {list_ch.mention} hiện chưa có link nhạc nào.")
        return

    embed = discord.Embed(
        title="💿 PHÁT NHẠC TỪ KÊNH LIST MUSIC",
        description=(
            f"Đã tìm thấy **{len(menu_items)} link nhạc** trong {list_ch.mention}.\n"
            f"• Chọn trực tiếp 1 bản nhạc ở danh sách thả xuống bên dưới, hoặc bấm nút **Random / Theo thứ tự**."
        ),
        color=discord.Color.blurple()
    )
    await ctx.send(embed=embed, view=ListMusicPromptView(menu_items=menu_items, show_cancel=False))


@bot.command(name="setlistmusic")
@commands.has_permissions(administrator=True)
async def set_list_music(ctx):
    list_music_channels[ctx.guild.id] = ctx.channel.id
    await ctx.send(f"✅ Đã thiết lập kênh {ctx.channel.mention} làm **kênh List Music**!")


@bot.command(name="skip")
async def skip_music(ctx):
    vc = ctx.guild.voice_client
    if vc and (vc.is_playing() or vc.is_paused()):
        skip_history_push.add(ctx.guild.id)
        stream_retry_counts.pop(ctx.guild.id, None)
        vc.stop()
        await ctx.send("⏭️ Đã chuyển sang bài tiếp theo!")
    else:
        await ctx.send("ℹ️ Hiện không có bài hát nào đang phát.")


@bot.command(name="pause")
async def pause_music(ctx):
    vc = ctx.guild.voice_client
    if vc and vc.is_playing():
        vc.pause()
        await ctx.send("⏸️ Đã tạm dừng phát nhạc.")


@bot.command(name="resume")
async def resume_music(ctx):
    vc = ctx.guild.voice_client
    if vc and vc.is_paused():
        vc.resume()
        await ctx.send("▶️ Đã tiếp tục phát nhạc.")


@bot.command(name="stop")
async def stop_music(ctx):
    manual_music_stopped.add(ctx.guild.id)
    stream_retry_counts.pop(ctx.guild.id, None)
    music_queues[ctx.guild.id].clear()
    current_tracks.pop(ctx.guild.id, None)
    vc = ctx.guild.voice_client
    if vc and (vc.is_playing() or vc.is_paused()):
        vc.stop()
    await ctx.send("⏹️ Đã dừng hẳn nhạc và xóa hàng chờ (bot vẫn ở lại canh an ninh phòng).")


@bot.command(name="queue")
async def show_queue(ctx):
    now_playing = current_tracks.get(ctx.guild.id)
    queue = list(music_queues[ctx.guild.id])
    if not now_playing and not queue:
        await ctx.send("📭 Hàng chờ nhạc hiện đang trống.")
        return

    lines = []
    if now_playing:
        lines.append(f"▶️ **Đang phát:** {now_playing['title']}")
    for idx, t in enumerate(queue[:10], start=1):
        label = t["title"] if t["title"] != "Bài hát trong List Music" else t["webpage_url"]
        lines.append(f"`{idx}.` {label}")
    if len(queue) > 10:
        lines.append(f"...và {len(queue) - 10} bài khác.")
    await ctx.send("\n".join(lines))


@bot.command(name="join")
async def join_voice(ctx):
    if not ctx.author.voice or not ctx.author.voice.channel:
        await ctx.send("❌ Bạn cần vào một phòng call trước!")
        return

    channel = ctx.author.voice.channel
    if is_bot_busy_in_other_room(ctx.guild, channel, ctx.author):
        await ctx.send(BUSY_ROOM_MSG)
        return

    vc = ctx.guild.voice_client
    if vc and vc.is_connected() and vc.channel != channel:
        await stop_music_on_room_change(ctx.guild)

    manual_voice_paused.discard(ctx.guild.id)
    manual_voice_room[ctx.guild.id] = channel.id

    try:
        if vc and vc.is_connected():
            if vc.channel != channel:
                await vc.move_to(channel)
            await ctx.guild.change_voice_state(channel=channel, self_mute=True, self_deaf=False)
        else:
            await channel.connect(self_mute=True, self_deaf=False)
        await ctx.send(f"🎙️ Bot đã vào canh phòng **{channel.name}**!")
    except Exception as e:
        await ctx.send(f"❌ Không thể vào phòng call: `{e}`")


@bot.command(name="leave")
async def leave_voice(ctx):
    if not can_control_bot_room(ctx.author):
        await ctx.send("❌ Chỉ **QUẢN TRỊ VIÊN**, **CREATOR** hoặc **KIỂM DUYỆT VIÊN** mới có quyền kết thúc / cho bot rời phòng call!")
        return

    manual_voice_room.pop(ctx.guild.id, None)
    manual_voice_paused.add(ctx.guild.id)
    await stop_music_on_room_change(ctx.guild)

    if ctx.guild.voice_client and ctx.guild.voice_client.is_connected():
        await ctx.guild.voice_client.disconnect(force=True)
        await ctx.send("👋 Bot đã dừng nhạc và rời phòng call (sẵn sàng cho phòng khác mượn bằng `!join`).")
    else:
        await ctx.send("ℹ️ Bot hiện không ở trong phòng call nào.")


@bot.command(name="setwelcome")
@commands.has_permissions(administrator=True)
async def set_welcome(ctx):
    welcome_channels[ctx.guild.id] = ctx.channel.id
    await ctx.send(f"✅ Đã thiết lập kênh {ctx.channel.mention} làm **kênh chào mừng**!")


@bot.command(name="setgoodbye")
@commands.has_permissions(administrator=True)
async def set_goodbye(ctx):
    goodbye_channels[ctx.guild.id] = ctx.channel.id
    await ctx.send(f"✅ Đã thiết lập kênh {ctx.channel.mention} làm **kênh tạm biệt**!")


@bot.command(name="setlog")
@commands.has_permissions(administrator=True)
async def set_log(ctx):
    log_channels[ctx.guild.id] = ctx.channel.id
    await ctx.send(f"✅ Đã thiết lập kênh {ctx.channel.mention} làm **kênh nhật ký an ninh (Security Log)**!")


@bot.command(name="resetwarn")
@commands.has_permissions(administrator=True)
async def reset_warn(ctx, member: discord.Member):
    key = (ctx.guild.id, member.id)
    user_violations.pop(key, None)
    voice_violations.pop(key, None)
    user_msg_timestamps.pop(key, None)
    user_channel_timestamps.pop(key, None)
    user_recent_contents.pop(key, None)
    punishment_cooldown.pop(key, None)
    voice_punish_cooldown.pop(key, None)
    await ctx.send(f"✅ Đã xóa toàn bộ lịch sử vi phạm (chat & voice) cho {member.mention}.")


@bot.command(name="unmute")
@commands.has_permissions(administrator=True)
async def unmute_member(ctx, member: discord.Member):
    try:
        await member.timeout(None, reason=f"Được gỡ mute bởi {ctx.author}")
        await ctx.send(f"🔊 Đã gỡ hạn chế (timeout) cho {member.mention}.")
    except Exception as e:
        await ctx.send(f"❌ Không thể gỡ mute: `{e}`")


@bot.command(name="vunmute")
@commands.has_permissions(mute_members=True)
async def voice_unmute(ctx, member: discord.Member):
    if not member.voice or not member.voice.channel:
        await ctx.send("❌ Thành viên phải đang ở trong phòng call để bot gỡ Mute Mic & Loa.")
        return
    try:
        BOT_VOICE_EDIT_BYPASS[(ctx.guild.id, member.id)] = datetime.now(timezone.utc).timestamp() + 4.0
        await member.edit(mute=False, deafen=False, reason=f"Gỡ Voice Mute bởi {ctx.author}")
        await ctx.send(f"🔊 Đã gỡ **Mute Mic & Mute Loa** cho {member.mention}.")
    except Exception as e:
        await ctx.send(f"❌ Không thể gỡ Voice Mute: `{e}`")


@bot.command(name="lock")
@commands.has_permissions(manage_channels=True)
async def lock_channel(ctx, channel: discord.TextChannel = None):
    target = channel or ctx.channel
    await target.set_permissions(ctx.guild.default_role, send_messages=False)
    await ctx.send(f"🔒 Đã **KHÓA** kênh {target.mention} (thành viên tạm thời không thể nhắn tin).")


@bot.command(name="unlock")
@commands.has_permissions(manage_channels=True)
async def unlock_channel(ctx, channel: discord.TextChannel = None):
    target = channel or ctx.channel
    await target.set_permissions(ctx.guild.default_role, send_messages=None)
    await ctx.send(f"🔓 Đã **MỞ KHÓA** kênh {target.mention}.")


@bot.command(name="lockserver")
@commands.has_permissions(administrator=True)
async def lock_server(ctx):
    count = 0
    for ch in ctx.guild.text_channels:
        try:
            await ch.set_permissions(ctx.guild.default_role, send_messages=False)
            count += 1
            await asyncio.sleep(0.3)
        except Exception:
            pass
    await ctx.send(f"🚨 **KHẨN CẤP:** Đã khóa toàn bộ **{count}** kênh chat trong máy chủ!")


@bot.command(name="unlockserver")
@commands.has_permissions(administrator=True)
async def unlock_server(ctx):
    count = 0
    for ch in ctx.guild.text_channels:
        try:
            await ch.set_permissions(ctx.guild.default_role, send_messages=None)
            count += 1
            await asyncio.sleep(0.3)
        except Exception:
            pass
    await ctx.send(f"🔓 Đã mở khóa lại **{count}** kênh chat trong máy chủ.")


@bot.command(name="slowmode")
@commands.has_permissions(manage_channels=True)
async def set_slowmode(ctx, seconds: int):
    seconds = max(0, min(seconds, 21600))
    await ctx.channel.edit(slowmode_delay=seconds)
    if seconds == 0:
        await ctx.send("⚡ Đã **TẮT** chế độ chậm cho kênh này.")
    else:
        await ctx.send(f"🐢 Đã bật chế độ chậm **{seconds} giây** cho kênh này.")


@bot.command(name="raidmode")
@commands.has_permissions(administrator=True)
async def toggle_raidmode(ctx, mode: str):
    if mode.lower() == "on":
        raid_mode_guilds[ctx.guild.id] = True
        await ctx.send("🚨 Đã **BẬT** chế độ Anti-Raid thủ công! Tài khoản mới tạo dưới 3 ngày vào server sẽ bị chặn.")
    elif mode.lower() == "off":
        raid_mode_guilds.pop(ctx.guild.id, None)
        await ctx.send("✅ Đã **TẮT** chế độ Anti-Raid.")
    else:
        await ctx.send("❗ Dùng `!raidmode on` hoặc `!raidmode off`.")


@bot.command(name="securitystatus")
@commands.has_permissions(administrator=True)
async def security_status(ctx):
    raid_active = "🟢 Đang BẬT" if is_raid_mode(ctx.guild.id) else "⚪ Đang TẮT"
    log_id = log_channels.get(ctx.guild.id, SECURITY_LOG_CHANNEL_ID)
    log_text = f"<#{log_id}>" if log_id else "Chưa cấu hình (dùng `!setlog`)"
    list_ch = find_list_music_channel(ctx.guild)
    list_text = list_ch.mention if list_ch else "Chưa tìm thấy (dùng `!setlistmusic`)"
    mc_ch = find_member_count_channel(ctx.guild)
    mc_text = f"`{mc_ch.name}`" if mc_ch else "Chưa tìm thấy (dùng `!setmembercount`)"
    embed = discord.Embed(
        title="🛡️ TRẠNG THÁI AN NINH MÁY CHỦ",
        description=(
            f"• **Anti-Spam / Anti-Profanity / Anti-Phishing:** 🟢 Đang hoạt động\n"
            f"• **Anti-Spam Siêu Tốc (mọi kênh & chat call):** 🟢 Bật (`{FAST_SPAM_THRESHOLD}` tin/`{FAST_SPAM_WINDOW_SECONDS:g}s`, `{AUTO_BURST_MSG_COUNT}` tin/`{AUTO_BURST_MAX_SPAN_SECONDS:g}s`, `{CROSS_CHANNEL_SPAM_CHANNELS}` kênh/`{CROSS_CHANNEL_SPAM_WINDOW:g}s` — L1: 10p | L2: 1 ngày | L3: Ban)\n"
            f"• **An ninh Voice & Soundboard (24/7 Auto):** 🟢 Đang hoạt động\n"
            f"• **Auto-Mute phòng có Admin (3 role kiểm soát):** 🟢 Đang hoạt động\n"
            f"• **Auto Phát Nhạc & Playlist (YT/SC/Spotify):** 🟢 Sẵn sàng\n"
            f"• **Kênh List Music:** {list_text}\n"
            f"• **Kênh Đếm Thành Viên:** {mc_text}\n"
            f"• **Anti-Nuke (Chống phá kênh/role/ban):** 🟢 Đang hoạt động\n"
            f"• **Chế độ Anti-Raid:** {raid_active}\n"
            f"• **Kênh Security Log:** {log_text}"
        ),
        color=discord.Color.blue()
    )
    await ctx.send(embed=embed)


# ==========================================
# WELCOME, GOODBYE, ANTI-RAID & LỌC BOT LẠ
# ==========================================

@bot.event
async def on_member_join(member: discord.Member):
    guild = member.guild
    now = datetime.now(timezone.utc)
    now_vn = datetime.now(VN_TZ).strftime("%d/%m/%Y lúc %H:%M:%S")

    if member.bot:
        embed = discord.Embed(
            title="🤖 PHÁT HIỆN BOT MỚI VÀO SERVER",
            description=f"Bot {member.mention} (`{member.id}`) vừa được thêm vào máy chủ lúc {now_vn}.",
            color=discord.Color.gold()
        )
        await send_security_log(guild, embed)
        await update_member_count_channel(guild)
        return

    join_timestamps[guild.id].append(now)
    recent_joins = [t for t in join_timestamps[guild.id] if (now - t).total_seconds() <= RAID_JOIN_WINDOW]
    if len(recent_joins) >= RAID_JOIN_THRESHOLD and not is_raid_mode(guild.id):
        raid_mode_guilds[guild.id] = now + timedelta(minutes=5)
        alert = discord.Embed(
            title="🚨 CẢNH BÁO RAID TỰ ĐỘNG",
            description=(
                f"Phát hiện **{len(recent_joins)} tài khoản** vào server trong {RAID_JOIN_WINDOW} giây!\n"
                f"Bot đã tự động bật **Anti-Raid Mode** trong **5 phút** để chặn tài khoản ảo."
            ),
            color=discord.Color.dark_red()
        )
        await send_security_log(guild, alert)

    account_age_days = (now - member.created_at).days
    if is_raid_mode(guild.id) and account_age_days < MIN_ACCOUNT_AGE_DAYS:
        try:
            await member.kick(reason=f"[Anti-Raid] Tài khoản mới tạo ({account_age_days} ngày) trong lúc Raid Mode")
            log_embed = discord.Embed(
                title="🛡️ ANTI-RAID ĐÃ CHẶN TÀI KHOẢN MỚI",
                description=f"Đã kick {member.mention} (`{member.id}`) — Tuổi tài khoản: **{account_age_days} ngày**.",
                color=discord.Color.orange()
            )
            await send_security_log(guild, log_embed)
            return
        except Exception:
            pass

    await update_member_count_channel(guild)

    channel_id = welcome_channels.get(guild.id, WELCOME_CHANNEL_ID)
    channel = guild.get_channel(channel_id)
    if channel:
        embed = discord.Embed(
            title=f"👋 CHÀO MỪNG BẠN ĐÃ ĐẾN VỚI {guild.name}",
            description=(
                f"Xin chào {member.mention}! Chúc bạn có những trải nghiệm vui vẻ tại Server.\n\n"
                f"💬 **CHAT Ở**: <#1379468628549963900>\n"
                f"💎 **PICK ROLE TẠI** <#1449337984779550720>\n"
                f"🛡️ **ĐỌC LUẬT MÁY CHỦ** <#1449315501787451402>"
            ),
            color=discord.Color.from_rgb(255, 100, 150)
        )
        embed.set_author(
            name=guild.name,
            icon_url=guild.icon.url if guild.icon else member.display_avatar.url
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_image(url="https://i.pinimg.com/originals/da/79/68/da7968c54b12ba7ebf7dfd70dd1faaf2.gif")
        embed.set_footer(text=f"{guild.name} • {now_vn}")

        await channel.send(content=f"Welcome {member.mention} to **{guild.name}**", embed=embed)


@bot.event
async def on_member_remove(member: discord.Member):
    await update_member_count_channel(member.guild)

    channel_id = goodbye_channels.get(member.guild.id, GOODBYE_CHANNEL_ID)
    channel = member.guild.get_channel(channel_id)

    if channel:
        embed = discord.Embed(
            title="😢 Thành viên rời server",
            description=f"**{member.name}** đã rời khỏi server. Hẹn gặp lại bạn vào một ngày gần nhất!",
            color=discord.Color.red()
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        await channel.send(embed=embed)


# KHỞI CHẠY WEB SERVER VÀ BOT 24/24 (CHỐNG DIE, CHỐNG TRÙNG PORT & CHỐNG RATE-LIMIT 429)
async def run_bot_forever():
    global bot_last_error, reconnect_attempt
    discord.utils.setup_logging(level=logging.INFO)

    while True:
        print(f"[Startup] Đang kết nối tới Discord Gateway (lần thử #{reconnect_attempt + 1})...", flush=True)
        try:
            async with bot:
                await bot.start(TOKEN, reconnect=True)
        except discord.LoginFailure as e:
            bot_last_error = f"LoginFailure: {e}"
            print(f"[LỖI TOKEN] {bot_last_error}", flush=True)
            raise ValueError("DISCORD_TOKEN không hợp lệ! Hãy kiểm tra lại biến môi trường.")
        except discord.PrivilegedIntentsRequired as e:
            bot_last_error = f"Thiếu Privileged Intents trên Discord Developer Portal: {e}"
            print(f"[LỖI INTENTS] {bot_last_error}", flush=True)
            await asyncio.sleep(60)
        except discord.HTTPException as e:
            bot_last_error = f"HTTP {e.status}: {e}"
            if e.status == 429:
                retry_after = 0.0
                try:
                    if e.response is not None:
                        ra_hdr = e.response.headers.get("Retry-After")
                        if ra_hdr:
                            retry_after = float(ra_hdr)
                except Exception:
                    retry_after = 0.0
                base_wait = min(120 * (2 ** min(reconnect_attempt, 3)), 600)
                wait_time = int(max(retry_after + 15, base_wait)) + random.randint(5, 20)
                print(
                    f"[Discord HTTP 429] IP Render đang bị Discord/Cloudflare giới hạn (Retry-After={retry_after}s). "
                    f"Tạm nghỉ {wait_time}s (Flask vẫn giữ 200 OK) rồi thử lại...",
                    flush=True
                )
            else:
                wait_time = min(20 * (2 ** min(reconnect_attempt, 3)), 180) + random.randint(2, 10)
                print(
                    f"[Discord HTTP {e.status}] Lỗi kết nối. Tạm nghỉ {wait_time}s (Flask vẫn giữ 200 OK) rồi thử lại...",
                    flush=True
                )
            reconnect_attempt += 1
            await asyncio.sleep(wait_time)
        except Exception as e:
            bot_last_error = f"{type(e).__name__}: {e}"
            wait_time = min(20 * (2 ** min(reconnect_attempt, 3)), 180) + random.randint(2, 10)
            print(f"[Connection Error] Mất kết nối ({e}). Nghỉ {wait_time}s rồi thử lại...", flush=True)
            traceback.print_exc()
            reconnect_attempt += 1
            await asyncio.sleep(wait_time)

        try:
            if hasattr(bot, "clear"):
                bot.clear()
        except Exception as clear_err:
            print(f"[Reset Client Warning] {clear_err}", flush=True)


if __name__ == "__main__":
    if not TOKEN:
        raise ValueError("Chưa cấu hình biến môi trường DISCORD_TOKEN!")
    keep_alive()
    asyncio.run(run_bot_forever())
