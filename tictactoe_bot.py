#!/usr/bin/env python3
"""
Axiom Tic-Tac-Toe Bot - Final Polished Version
Features: Categorized Help Menu, Clean Start Message, Unchanged Game Logic
"""

import os
import logging
import time
from typing import Dict, Optional, Tuple
from pyrogram import Client, filters
from pyrogram.types import Message, InlineKeyboardButton, InlineKeyboardMarkup, CallbackQuery
from pyrogram.enums import ButtonStyle, ParseMode
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(format='%(asctime)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

try:
    API_ID = int(os.getenv("API_ID", 0))
    API_HASH = os.getenv("API_HASH", "")
    BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
except:
    exit(1)

app = Client("tictactoe_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)

# Game Storage
active_games: Dict[int, dict] = {}
player_sessions: Dict[int, int] = {}  # user_id -> chat_id

class TicTacToeGame:
    def __init__(self, chat_id: int, player1_id: int, player1_name: str, msg_id: Optional[int] = None):
        self.chat_id = chat_id
        self.msg_id = msg_id
        self.board = [''] * 9  # Empty cells
        self.player1 = {
            'id': player1_id,
            'name': player1_name,
            'symbol': 'X',
            'wins': 0
        }
        self.player2 = {
            'id': None,
            'name': None,
            'symbol': 'O',
            'wins': 0
        }
        self.current_turn = 'X'  # X always starts
        self.winner = None
        self.game_over = False
        self.moves_count = 0
        self.selected_cell = None  # For two-tap selection
        self.created_at = time.time()
    
    def is_valid_move(self, position: int) -> bool:
        return 0 <= position < 9 and self.board[position] == ''
    
    def make_move(self, position: int, symbol: str) -> Tuple[bool, str]:
        if not self.is_valid_move(position):
            return False, "𝐂‌єʟʟ ᴧʟꝛєᴧᴅʏ ғɪʟʟєᴅ!"
        
        self.board[position] = symbol
        self.moves_count += 1
        
        if self.check_winner(symbol):
            self.winner = symbol
            self.game_over = True
            winner_name = self.player1['name'] if symbol == 'X' else self.player2['name']
            if symbol == 'X':
                self.player1['wins'] += 1
            else:
                self.player2['wins'] += 1
            return True, f"{winner_name} 𝐖‌𝐈‌𝐍‌𝐒‌!"
        
        if self.moves_count == 9:
            self.game_over = True
            self.current_turn = 'O' if symbol == 'X' else 'X'
            return True, "𝐆‌ᴧϻє 𝐃‌ꝛᴧᴡ!"
        
        self.current_turn = 'O' if symbol == 'X' else 'X'
        self.selected_cell = None
        return True, "𝐌‌σᴠє sυᴄᴄєssғυʟ!"
    
    def check_winner(self, symbol: str) -> bool:
        winning_combinations = [
            [0, 1, 2], [3, 4, 5], [6, 7, 8],
            [0, 3, 6], [1, 4, 7], [2, 5, 8],
            [0, 4, 8], [2, 4, 6]
        ]
        return any(all(self.board[pos] == symbol for pos in combo) for combo in winning_combinations)
    
    def get_current_player(self) -> dict:
        return self.player1 if self.current_turn == 'X' else self.player2
    
    def get_opponent(self, user_id: int) -> Optional[dict]:
        if user_id == self.player1['id']:
            return self.player2
        elif user_id == self.player2['id']:
            return self.player1
        return None

def create_game_keyboard(game: TicTacToeGame) -> InlineKeyboardMarkup:
    keyboard = []
    
    for row in range(3):
        buttons_row = []
        for col in range(3):
            position = row * 3 + col
            cell_value = game.board[position]
            
            if cell_value == 'X':
                button_text = "❌"
                button_style = ButtonStyle.DANGER
            elif cell_value == 'O':
                button_text = "⭕"
                button_style = ButtonStyle.SUCCESS
            else:
                button_text = " "
                button_style = ButtonStyle.PRIMARY
            
            button = InlineKeyboardButton(
                text=button_text,
                callback_data=f"cell_{position}",
                style=button_style
            )
            buttons_row.append(button)
        keyboard.append(buttons_row)
    
    if game.game_over:
        if game.winner:
            winner_name = game.player1['name'] if game.winner == 'X' else game.player2['name']
            status_text = f"{winner_name} 𝐖‌ɪηs!"
        else:
            status_text = "𝐆‌ᴧϻє 𝐃‌ꝛᴧᴡ!"
    else:
        current_player = game.get_current_player()
        if current_player['name']:
            symbol_emoji = "❌" if current_player['symbol'] == 'X' else "⭕"
            status_text = f"{current_player['name']}'s 𝐓‌υꝛη {symbol_emoji}"
        else:
            status_text = "𝐖‌ᴧɪᴛɪηɢ ғσꝛ 𝐏‌ʟᴧʏєꝛ 𝟸 ᴛσ ᴊσɪη..."
    
    keyboard.append([InlineKeyboardButton(status_text, callback_data="status_info", style=ButtonStyle.DANGER)])
    
    if game.player2['id']:
        keyboard.append([
            InlineKeyboardButton("🔄 𝐍‌єᴡ 𝐆‌ᴧϻє", callback_data="new_game", style=ButtonStyle.PRIMARY),
            InlineKeyboardButton("📊 𝐒‌ᴛᴧᴛs", callback_data="view_stats", style=ButtonStyle.PRIMARY)
        ])
    
    return InlineKeyboardMarkup(keyboard)

def get_game_caption(game: TicTacToeGame) -> str:
    player1_mention = f"<a href='tg://user?id={game.player1['id']}'>{game.player1['name']}</a>"
    
    if game.player2['name']:
        player2_mention = f"<a href='tg://user?id={game.player2['id']}'>{game.player2['name']}</a>"
    else:
        player2_mention = "𝐖‌ᴧɪᴛɪηɢ..."
    
    caption = (
        f"❌ <b>𝐏‌ʟᴧʏєꝛ 1:</b> {player1_mention}\n"
        f"⭕ <b>𝐏‌ʟᴧʏєꝛ 2:</b> {player2_mention}\n\n"
    )
    
    if game.game_over:
        if game.winner:
            winner_name = game.player1['name'] if game.winner == 'X' else game.player2['name']
            caption += f"🏆 <b>{winner_name} 𝐖‌𝐈‌𝐍‌𝐒‌!</b>\n\n"
            caption += f"𝐏‌𝟷 𝐖‌ɪηs: {game.player1['wins']} | 𝐏‌2 𝐖‌ɪηs: {game.player2['wins']}"
        else:
            caption += "🤝 <b>𝐆‌ᴧϻє 𝐃‌ꝛᴧᴡ!</b>\n\n"
            caption += f"📊 𝐏‌𝟷 𝐖‌ɪηs: {game.player1['wins']} | 𝐏‌2 𝐖‌ɪηs: {game.player2['wins']}"
    else:
        current_player = game.get_current_player()
        if current_player['name']:
            caption += f"⏳ <b>{current_player['name']}'s 𝐓‌υꝛη</b>\n"
            caption += "𝐓‌ᴧᴘ ᴧ ɢꝛєєη ʙυᴛᴛση ᴛσ sєʟєᴄᴛ & ᴘʟᴧʏ!"
        else:
            caption += "<b>𝐓‌ʏᴘє /join ᴛσ ᴘʟᴧʏ</b>"
    
    return caption

async def send_game_message(chat_id: int, game: TicTacToeGame, text: str = None):
    caption = get_game_caption(game)
    keyboard = create_game_keyboard(game)
    
    try:
        if game.msg_id:
            await app.edit_message_text(
                chat_id=chat_id,
                message_id=game.msg_id,
                text=caption,
                reply_markup=keyboard,
                parse_mode=ParseMode.HTML
            )
        else:
            msg = await app.send_message(
                chat_id=chat_id,
                text=caption,
                reply_markup=keyboard,
                parse_mode=ParseMode.HTML
            )
            game.msg_id = msg.id
            return msg
    except Exception as e:
        logger.error(f"Send/update error: {e}")
        msg = await app.send_message(
            chat_id=chat_id,
            text=caption,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML
        )
        game.msg_id = msg.id
        return msg

# ==========================================
# NEW: Clean Start Command with Buttons
# ==========================================
@app.on_message(filters.command("start"))
async def start_command(client: Client, message: Message):
    bot_username = (await client.get_me()).username
    start_text = (
        "<b>🎮 Welcome to Axiom Tic-Tac-Toe Bot!</b>\n\n"
        "Challenge your friends to a classic game of Tic-Tac-Toe right here in Telegram. Fast, fun, and fully interactive!\n\n"
        "👇 <b>Use the buttons below to get started:</b>"
    )
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("📖 Help & Commands", callback_data="help_main", style=ButtonStyle.PRIMARY)],
        [InlineKeyboardButton("👥 Add to Group", url=f"https://t.me/{bot_username}?startgroup=true", style=ButtonStyle.SUCCESS)]
    ])
    await message.reply_text(start_text, reply_markup=keyboard, parse_mode=ParseMode.HTML)

# ==========================================
# NEW: Categorized Help Command
# ==========================================
@app.on_message(filters.command("help"))
async def help_command(client: Client, message: Message):
    text = (
        "<b>📚 Help & Commands</b>\n\n"
        "Select a category below to view specific commands and their descriptions."
    )
    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("🎮 Game Commands", callback_data="help_game", style=ButtonStyle.SUCCESS)],
        [InlineKeyboardButton("⚙️ Management", callback_data="help_manage", style=ButtonStyle.PRIMARY)],
        [InlineKeyboardButton("📊 Stats & Info", callback_data="help_stats", style=ButtonStyle.PRIMARY)],
        [InlineKeyboardButton("🔙 Back to Start", callback_data="help_back_to_start", style=ButtonStyle.DANGER)]
    ])
    await message.reply_text(text, reply_markup=keyboard, parse_mode=ParseMode.HTML)

# ==========================================
# NEW: Help Category Callback Handler
# ==========================================
@app.on_callback_query(filters.regex("^help_"))
async def help_callback(client: Client, query: CallbackQuery):
    data = query.data
    
    if data == "help_main":
        text = "<b>📚 Help & Commands</b>\n\nSelect a category below to view specific commands and their descriptions."
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("🎮 Game Commands", callback_data="help_game", style=ButtonStyle.SUCCESS)],
            [InlineKeyboardButton("⚙️ Management", callback_data="help_manage", style=ButtonStyle.PRIMARY)],
            [InlineKeyboardButton("📊 Stats & Info", callback_data="help_stats", style=ButtonStyle.PRIMARY)],
            [InlineKeyboardButton("🔙 Back to Start", callback_data="help_back_to_start", style=ButtonStyle.DANGER)]
        ])
        await query.message.edit_text(text, reply_markup=keyboard, parse_mode=ParseMode.HTML)
        
    elif data == "help_game":
        text = (
            "<b>🎮 Game Commands</b>\n\n"
            "<b>/newttt</b> - Create a new Tic-Tac-Toe game.\n"
            "<b>/join</b> - Join an existing game as Player 2 (O).\n\n"
            "<i>Tap the buttons below to navigate.</i>"
        )
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("⚙️ Management", callback_data="help_manage", style=ButtonStyle.PRIMARY)],
            [InlineKeyboardButton("📊 Stats & Info", callback_data="help_stats", style=ButtonStyle.PRIMARY)],
            [InlineKeyboardButton("🔙 Back", callback_data="help_main", style=ButtonStyle.DANGER)]
        ])
        await query.message.edit_text(text, reply_markup=keyboard, parse_mode=ParseMode.HTML)
        
    elif data == "help_manage":
        text = (
            "<b>⚙️ Management Commands</b>\n\n"
            "<b>/newgame</b> - Restart the current game with the same players.\n"
            "<b>/endgame</b> - Completely delete the current game session to start fresh with new players.\n\n"
            "<i>Tap the buttons below to navigate.</i>"
        )
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("🎮 Game Commands", callback_data="help_game", style=ButtonStyle.SUCCESS)],
            [InlineKeyboardButton("📊 Stats & Info", callback_data="help_stats", style=ButtonStyle.PRIMARY)],
            [InlineKeyboardButton("🔙 Back", callback_data="help_main", style=ButtonStyle.DANGER)]
        ])
        await query.message.edit_text(text, reply_markup=keyboard, parse_mode=ParseMode.HTML)
        
    elif data == "help_stats":
        text = (
            "<b>📊 Stats & Info Commands</b>\n\n"
            "<b>/mygame</b> - Check the status of your active game.\n"
            "<b>/stats</b> - View your overall win rate and statistics.\n\n"
            "<i>Tap the buttons below to navigate.</i>"
        )
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("🎮 Game Commands", callback_data="help_game", style=ButtonStyle.SUCCESS)],
            [InlineKeyboardButton("⚙️ Management", callback_data="help_manage", style=ButtonStyle.PRIMARY)],
            [InlineKeyboardButton("🔙 Back", callback_data="help_main", style=ButtonStyle.DANGER)]
        ])
        await query.message.edit_text(text, reply_markup=keyboard, parse_mode=ParseMode.HTML)

    elif data == "help_back_to_start":
        bot_username = (await client.get_me()).username
        text = (
            "<b>🎮 Welcome to Axiom Tic-Tac-Toe Bot!</b>\n\n"
            "Challenge your friends to a classic game of Tic-Tac-Toe right here in Telegram. Fast, fun, and fully interactive!\n\n"
            "👇 <b>Use the buttons below to get started:</b>"
        )
        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton("📖 Help & Commands", callback_data="help_main", style=ButtonStyle.PRIMARY)],
            [InlineKeyboardButton("👥 Add to Group", url=f"https://t.me/{bot_username}?startgroup=true", style=ButtonStyle.SUCCESS)]
        ])
        await query.message.edit_text(text, reply_markup=keyboard, parse_mode=ParseMode.HTML)

    await query.answer()

# ==========================================
# EXISTING GAME LOGIC (100% UNTOUCHED)
# ==========================================
@app.on_message(filters.command("newttt"))
async def new_game_command(client: Client, message: Message):
    chat_id = message.chat.id
    
    if chat_id in active_games:
        existing_game = active_games[chat_id]
        if existing_game.player1['id'] == message.from_user.id or \
           (existing_game.player2['id'] and existing_game.player2['id'] == message.from_user.id):
            return await message.reply(
                "⛔️ 𝐘‌συ ᴧʟꝛєᴧᴅʏ ʜᴧᴠє ᴧη ᴧᴄᴛɪᴠє ɢᴧϻє!\n"
                "𝐔‌sє /newgame ᴛσ ꝛєsᴛᴧꝛᴛ ᴡɪᴛʜ sᴧϻє ᴘʟᴧʏєꝛ,\n"
                "σꝛ /endgame ᴛσ ᴄʟєᴧꝛ ɪᴛ ᴄσϻᴘʟєᴛєʟʏ.",
                parse_mode=ParseMode.MARKDOWN
            )
    
    player1_name = message.from_user.first_name
    game = TicTacToeGame(chat_id, message.from_user.id, player1_name)
    active_games[chat_id] = game
    player_sessions[message.from_user.id] = chat_id
    
    await send_game_message(chat_id, game)
    try:
        await message.delete()
    except:
        pass

@app.on_message(filters.command("newgame"))
async def reset_game_command(client: Client, message: Message):
    chat_id = message.chat.id
    
    if chat_id not in active_games:
        return await message.reply("𝐍‌σ ᴧᴄᴛɪᴠє ɢᴧϻє ғσυηᴅ!\n𝐔‌sє /newttt.", parse_mode=ParseMode.MARKDOWN)
    
    game = active_games[chat_id]
    
    if message.from_user.id not in [game.player1['id'], game.player2['id']]:
        return await message.reply("⛔️ 𝐘‌συ ᴧꝛє ησᴛ ᴘᴧꝛᴛ σғ ᴛʜɪs ɢᴧϻє!", parse_mode=ParseMode.MARKDOWN)
    
    game.board = [''] * 9
    game.current_turn = 'X'
    game.winner = None
    game.game_over = False
    game.moves_count = 0
    game.selected_cell = None
    
    await message.reply("🔄 𝐆‌ᴧϻє ꝛєsᴛᴧꝛᴛєᴅ!\n❌ 𝐗‌ ɢσєs ғɪꝛsᴛ!", parse_mode=ParseMode.MARKDOWN)
    await send_game_message(chat_id, game)

@app.on_message(filters.command("endgame"))
async def end_game_command(client: Client, message: Message):
    chat_id = message.chat.id
    user_id = message.from_user.id
    
    if chat_id not in active_games:
        return await message.reply("𝐍‌σ ᴧᴄᴛɪᴠє ɢᴧϻє ғσυηᴅ ᴛσ єηᴅ!\n𝐔‌sє /newttt ᴛσ sᴛᴧꝛᴛ ᴧ ηєᴡ σηє.", parse_mode=ParseMode.MARKDOWN)
    
    game = active_games[chat_id]
    
    if user_id not in [game.player1['id'], game.player2['id']]:
        return await message.reply("⛔️ 𝐎‌ηʟʏ ᴘʟᴧʏєꝛs ᴄᴧη єηᴅ ᴛʜɪs ɢᴧϻє!", parse_mode=ParseMode.MARKDOWN)
    
    if game.player1['id'] in player_sessions:
        del player_sessions[game.player1['id']]
    if game.player2['id'] and game.player2['id'] in player_sessions:
        del player_sessions[game.player2['id']]
        
    del active_games[chat_id]
    
    await message.reply(
        "🗑️ 𝐆‌ᴧϻє ᴇηᴅєᴅ sυᴄᴄєssғυʟʟʏ!\n"
        "𝐘‌συ ᴄᴧη ησᴡ υsє /newttt ᴛσ sᴛᴧꝛᴛ ᴧ ғꝛєsʜ ɢᴧϻє ᴡɪᴛʜ ᴧηʏσηє.",
        parse_mode=ParseMode.MARKDOWN
    )

@app.on_message(filters.command("join"))
async def join_game_command(client: Client, message: Message):
    chat_id = message.chat.id
    
    if chat_id not in active_games:
        return await message.reply("𝐍‌σ ᴧᴄᴛɪᴠє ɢᴧϻє ғσυηᴅ!\n𝐔‌sє /newttt.", parse_mode=ParseMode.MARKDOWN)
    
    game = active_games[chat_id]
    
    if game.player2['id']:
        return await message.reply("⛔️ 𝐆‌ᴧϻє ᴧʟꝛєᴧᴅʏ ғυʟʟ!", parse_mode=ParseMode.MARKDOWN)
    
    if message.from_user.id == game.player1['id']:
        return await message.reply("⛔️ 𝐘‌συ ᴄꝛєᴧᴛєᴅ ᴛʜɪs ɢᴧϻє!", parse_mode=ParseMode.MARKDOWN)
    
    game.player2['id'] = message.from_user.id
    game.player2['name'] = message.from_user.first_name
    player_sessions[message.from_user.id] = chat_id
    
    await message.reply(
        f"✅ <b>{message.from_user.first_name} ᴊσɪηєᴅ ᴧs 𝐏‌ʟᴧʏєꝛ 𝟸!</b>\n\n"
        f"🎮 <b>𝐆‌ᴧϻє 𝐒‌ᴛᴧꝛᴛєᴅ!</b>\n"
        f"❌ {game.player1['name']} ɢσєs ғɪꝛsᴛ!",
        parse_mode=ParseMode.HTML
    )
    await send_game_message(chat_id, game)

@app.on_callback_query(filters.regex(r"^cell_(\d+)$"))
async def cell_callback(client: Client, query: CallbackQuery):
    chat_id = query.message.chat.id
    
    if chat_id not in active_games:
        return await query.answer("𝐆‌ᴧϻє ησᴛ ғσυηᴅ!", show_alert=True)
    
    game = active_games[chat_id]
    position = int(query.data.split("_")[1])
    
    if game.game_over:
        return await query.answer("𝐆‌ᴧϻє ɪs σᴠєꝛ!", show_alert=True)
    
    if not game.player2['id']:
        return await query.answer("𝐖‌ᴧɪᴛɪηɢ ғσꝛ 𝐏‌ʟᴧʏєꝛ 𝟸!", show_alert=True)
    
    current_player = game.get_current_player()
    if query.from_user.id != current_player['id']:
        return await query.answer(f"It's {current_player['name']}'s turn!", show_alert=True)
    
    if not game.is_valid_move(position):
        return await query.answer("𝐂‌єʟʟ ᴧʟꝛєᴧᴅʏ ғɪʟʟєᴅ!", show_alert=True)
    
    success, msg = game.make_move(position, current_player['symbol'])
    
    if success:
        await send_game_message(chat_id, game)
        await query.answer(f"✅ {msg}", show_alert=False)
    else:
        await query.answer(msg, show_alert=True)

@app.on_callback_query(filters.regex("^(status_info|new_game|view_stats)$"))
async def other_callbacks(client: Client, query: CallbackQuery):
    chat_id = query.message.chat.id
    
    if chat_id not in active_games:
        return await query.answer("𝐆‌ᴧϻє ησᴛ ғσυηᴅ!", show_alert=True)
    
    game = active_games[chat_id]
    
    if query.data == "status_info":
        await query.answer("𝐉‌υsᴛ ᴘʟᴧʏ ʏσυꝛ ᴛυꝛη!", show_alert=False)
    
    elif query.data == "new_game":
        if query.from_user.id not in [game.player1['id'], game.player2['id']]:
            return await query.answer("𝐍‌σᴛ ʏσυꝛ ɢᴧϻє!", show_alert=True)
        
        game.board = [''] * 9
        game.current_turn = 'X'
        game.winner = None
        game.game_over = False
        game.moves_count = 0
        game.selected_cell = None
        
        await send_game_message(chat_id, game)
        await query.answer("🔄 𝐍‌єᴡ 𝐆‌ᴧϻє 𝐒‌ᴛᴧꝛᴛєᴅ!", show_alert=False)
    
    elif query.data == "view_stats":
        p1_wins = game.player1['wins']
        p2_wins = game.player2['wins']
        
        stats_text = (
            f"📊 𝐆‌ᴧϻє 𝐒‌ᴛᴧᴛɪsᴛɪᴄs\n\n"
            f"{game.player1['name']}: {p1_wins} ᴡɪηs\n"
            f"⭕ {game.player2['name']}: {p2_wins} ᴡɪηs\n\n"
            f"🎮 𝐂‌υꝛꝛєηᴛ ɢᴧϻє: {'Over' if game.game_over else 'Active'}"
        )
        await query.answer(stats_text, show_alert=True)

@app.on_message(filters.command("mygame"))
async def my_game_command(client: Client, message: Message):
    user_id = message.from_user.id
    
    if user_id not in player_sessions:
        return await message.reply("𝐍‌σ ᴧᴄᴛɪᴠє ɢᴧϻє ғσυηᴅ!\n𝐔‌sє /newttt.", parse_mode=ParseMode.MARKDOWN)
    
    chat_id = player_sessions[user_id]
    
    if chat_id not in active_games:
        del player_sessions[user_id]
        return await message.reply("❌ 𝐆‌ᴧϻє sєssɪση єxᴘɪꝛєᴅ!", parse_mode=ParseMode.MARKDOWN)
    
    game = active_games[chat_id]
    caption = get_game_caption(game)
    await message.reply(caption, parse_mode=ParseMode.HTML)

@app.on_message(filters.command("stats"))
async def stats_command(client: Client, message: Message):
    user_id = message.from_user.id
    total_wins = 0
    total_games = 0
    
    for chat_id, game in active_games.items():
        if user_id in [game.player1['id'], game.player2['id']]:
            total_games += 1
            if game.player1['id'] == user_id:
                total_wins += game.player1['wins']
            else:
                total_wins += game.player2['wins']
    
    if total_games > 0:
        win_rate = (total_wins/total_games*100) if total_games > 0 else 0
        stats_text = (
            f"📊 <b>𝐘‌συꝛ 𝐒‌ᴛᴧᴛɪsᴛɪᴄs</b>\n\n"
            f"🎮 𝐀‌ᴄᴛɪᴠє 𝐆‌ᴧϻєs: {total_games}\n"
            f" 𝐓‌σᴛᴧʟ 𝐖‌ɪηs: {total_wins}\n"
            f"🎯 𝐖‌ɪη 𝐑‌ᴧᴛє: {win_rate:.1f}%"
        )
    else:
        stats_text = "📊 𝐍‌σ ɢᴧϻєs ᴘʟᴧʏєᴅ ʏєᴛ!"
    
    await message.reply(stats_text, parse_mode=ParseMode.HTML)

if __name__ == "__main__":
    logger.info("⭕ Tic-Tac-Toe Bot Started - Final Polished")
    app.run()
