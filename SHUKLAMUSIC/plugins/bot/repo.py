from pyrogram import filters
from pyrogram.enums import ButtonStyle
from pyrogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from SHUKLAMUSIC import app
from config import BOT_USERNAME
from SHUKLAMUSIC.utils.errors import capture_err
import httpx


# ── AURAVXX × MUSIC EMOJIS ──
_E_CROWN = "♛"
_E_BLACK = "🖤"
_E_ROSE = "🥀"
_E_SPARK = "✨"
_E_MUSIC = "🎧"
_E_DIAMOND = "💎"
_E_MOON = "🌙"


start_txt = (
    f"{_E_CROWN} {_E_SPARK} <b>𝐀𝐔𝐑𝐀𝐕𝐗𝐗 × 𝐌𝐔𝐒𝐈𝐂 ♪</b> {_E_DIAMOND}\n\n"
    f"{_E_ROSE} ᴡᴇʟᴄᴏᴍᴇ ᴛᴏ ᴛʜᴇ ᴀᴜʀᴀ ᴡᴏʀʟᴅ!\n"
    f"{_E_MUSIC} ʏᴏᴜʀ ᴍᴜsɪᴄ, ʏᴏᴜʀ ᴠɪʙᴇ, ʏᴏᴜʀ ᴀᴜʀᴀ.\n\n"
    f"<pre>"
    f"{_E_SPARK} ʙᴏᴛ sᴛᴀᴛᴜs : ᴏɴʟɪɴᴇ\n"
    f"{_E_DIAMOND} ᴘʟᴀᴛғᴏʀᴍ   : ᴛᴇʟᴇɢʀᴀᴍ\n"
    f"{_E_MUSIC} ᴍᴜsɪᴄ      : ᴇɴᴀʙʟᴇᴅ"
    f"</pre>\n\n"
    f"{_E_CROWN} ᴘᴏᴡᴇʀᴇᴅ ʙʏ "
    f"<a href=\"https://t.me/sexuauratic\">𝐀𝐔𝐑𝐀𝐕𝐗𝐗</a>\n"
    f"{_E_BLACK} {_E_ROSE} {_E_SPARK} {_E_MOON}"
)


@app.on_message(filters.command("repo"))
async def start(_, msg):
    buttons = [
        [
            InlineKeyboardButton(
                text="˹sᴜᴘᴘᴏʀᴛ˼",
                url="https://t.me/+6W9KV-Y5n5I0Yzc1",
                style=ButtonStyle.PRIMARY,
            ),
            InlineKeyboardButton(
                text="˹ᴜᴩᴅᴀᴛᴇs˼",
                url="https://t.me/AURATIEMEMOIR",
                style=ButtonStyle.SUCCESS,
            ),
        ],
        [
            InlineKeyboardButton(
                text="♛ ᴅᴇᴠᴇʟᴏᴘᴇʀ",
                url="https://t.me/sexuauratic",
                style=ButtonStyle.DANGER,
            ),
        ],
    ]

    await msg.reply_photo(
        photo="https://files.catbox.moe/w707vp.jpg",
        caption=start_txt,
        reply_markup=InlineKeyboardMarkup(buttons),
    )
