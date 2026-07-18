#!/usr/bin/env python3
"""
Axiom Ludo Bot V2 - Improved with Modes & Better UI
"""

import os
import sys
import json
import random
import logging
import io
import asyncio
from datetime import datetime
from typing import Dict, Optional, List, Tuple

from pyrogram import Client, filters
from pyrogram.types import Message, InlineKeyboardButton, InlineKeyboardMarkup, CallbackQuery, InputMediaPhoto
from pyrogram.enums import ButtonStyle, ParseMode
from PIL import Image, ImageDraw, ImageFont
import redis
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

# Config
try:
    API_ID = int(os.getenv("API_ID", 0))
    API_HASH = os.getenv("API_HASH", "")
    BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
    if not all([API_ID, API_HASH, BOT_TOKEN]):
        logger.error("❌ Missing Env Variables!")
        sys.exit(1)
except ValueError as e:
    logger.error(f"❌ Config Error: {e}")
    sys.exit(1)

app = Client("axiom_ludo_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN, workdir=".")

redis_client: Optional[redis.Redis] = None
try:
    redis_client = redis.from_url(REDIS_URL, decode_responses=True)
    redis_client.ping()
    logger.info("✅ Redis Connected")
except Exception as e:
    redis_client = None
    logger.warning(f"⚠️ Redis Failed: {e}")

active_games: Dict[int, dict] = {}

# --- LUDO PATH COORDINATES ---
PATH_COORDS = [
    (6,1),(6,2),(6,3),(6,4),(6,5), (5,6),(4,6),(3,6),(2,6),(1,6),(0,6),
    (0,7),(0,8), (1,8),(2,8),(3,8),(4,8),(5,8), (6,9),(6,10),(6,11),(6,12),(6,13),(6,14),
    (7,14),(8,14), (8,13),(8,12),(8,11),(8,10),(8,9), (9,8),(10,8),(11,8),(12,8),(13,8),(14,8),
    (14,7),(14,6), (13,6),(12,6),(11,6),(10,6),(9,6), (8,5),(8,4),(8,3),(8,2),(8,1),(8,0),
    (7,0),(6,0)
]

HOME_RED = [(7,1),(7,2),(7,3),(7,4),(7,5),(7,6)]
HOME_GREEN = [(7,13),(7,12),(7,11),(7,10),(7,9),(7,8)]
BASE_RED = [(1,1),(1,4),(4,1),(4,4)]
BASE_GREEN = [(10,10),(10,13),(13,10),(13,13)]
SAFE_SPOTS = [0, 8, 13, 21, 26, 34, 39, 47]

class LudoGame:
    def __init__(self, chat_id: int, mode: str = "computer"):
        self.chat_id = chat_id
        self.mode = mode  # "computer" or "2player"
        self.turn = 0  # 0 = Red (Player 1), 1 = Green (Player 2/CPU)
        self.dice_value = 0
        self.waiting_for_move = False
        self.winner = None
        self.players = {0: None, 1: None}  # user_id
        self.tokens = {0: [-1, -1, -1, -1], 1: [-1, -1, -1, -1]}
        self.message_id = None
        
    def roll_dice(self):
        self.dice_value = random.randint(1, 6)
        return self.dice_value
    
    def get_valid_moves(self, player: int, dice: int) -> List[int]:
        valid = []
        for i in range(4):
            pos = self.tokens[player][i]
            if pos == 58: continue
            
            if pos == -1:
                if dice == 6: valid.append(i)
            else:
                if pos < 52:
                    current_progress = (pos - (0 if player == 0 else 26)) % 52
                else:
                    current_progress = 52 + (pos - 52)
                
                if current_progress + dice <= 56:
                    valid.append(i)
        return valid
    
    def move_token(self, player: int, token_idx: int, dice: int):
        pos = self.tokens[player][token_idx]
        
        if pos == -1:
            self.tokens[player][token_idx] = 0 if player == 0 else 26
        else:
            self.tokens[player][token_idx] += dice
            new_pos = self.tokens[player][token_idx]
            
            if new_pos < 52 and new_pos not in SAFE_SPOTS:
                opponent = 1 - player
                for i in range(4):
                    if self.tokens[opponent][i] == new_pos:
                        self.tokens[opponent][i] = -1
        
        if all(t >= 58 for t in self.tokens[player]):
            self.winner = player

def draw_ludo_board(game: LudoGame) -> io.BytesIO:
    size = 600
    cell = size // 15
    img = Image.new('RGB', (size, size), '#ffffff')
    draw = ImageDraw.Draw(img)
    
    # Draw grid
    for i in range(16):
        draw.line([(i*cell, 0), (i*cell, size)], fill='#ddd', width=1)
        draw.line([(0, i*cell), (size, i*cell)], fill='#ddd', width=1)
    
    # Color bases
    draw.rectangle([0, 0, 6*cell, 6*cell], fill='#ffb3b3', outline='#ff0000', width=3)
    draw.rectangle([9*cell, 9*cell, 15*cell, 15*cell], fill='#b3ffb3', outline='#00aa00', width=3)
    
    # Color paths
    for r, c in PATH_COORDS:
        draw.rectangle([c*cell+1, r*cell+1, (c+1)*cell-1, (r+1)*cell-1], fill='#fff', outline='#ccc')
    
    for r, c in HOME_RED:
        draw.rectangle([c*cell+1, r*cell+1, (c+1)*cell-1, (r+1)*cell-1], fill='#ff9999', outline='#ff6666')
    for r, c in HOME_GREEN:
        draw.rectangle([c*cell+1, r*cell+1, (c+1)*cell-1, (r+1)*cell-1], fill='#99ff99', outline='#66ff66')
    
    # Center
    draw.rectangle([6*cell, 6*cell, 9*cell, 9*cell], fill='#ffff99', outline='#ffcc00', width=3)
    
    # Draw tokens
    colors = ['#ff0000', '#00aa00']
    for p in [0, 1]:
        for i, pos in enumerate(game.tokens[p]):
            x, y = 0, 0
            if pos == -1:
                x, y = BASE_RED[i] if p == 0 else BASE_GREEN[i]
            elif pos >= 58:
                continue
            elif pos > 51:
                idx = pos - 52
                if idx < len(HOME_RED):
                    x, y = HOME_RED[idx] if p == 0 else HOME_GREEN[idx]
            else:
                x, y = PATH_COORDS[pos]
            
            cx = x * cell + cell//2
            cy = y * cell + cell//2
            draw.ellipse([cx-18, cy-18, cx+18, cy+18], fill=colors[p], outline='#000', width=3)
            draw.text((cx-6, cy-10), str(i+1), fill='white', font=ImageFont.load_default())
    
    # Turn indicator
    turn_text = "RED (YOU)" if game.turn == 0 else "GREEN (CPU)" if game.mode == "computer" else "GREEN (P2)"
    turn_color = '#ff0000' if game.turn == 0 else '#00aa00'
    draw.text((10, 10), f"TURN: {turn_text}", fill=turn_color)
    if game.dice_value > 0:
        draw.text((10, 35), f"DICE: {game.dice_value}", fill='#000')
    
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    buf.seek(0)
    return buf

async def send_ludo_update(obj, game: LudoGame, caption: str, is_new=False):
    img_buf = draw_ludo_board(game)
    
    buttons = []
    if game.winner is not None:
        winner_text = "🎉 YOU WIN!" if game.winner == 0 else " CPU WINS!" if game.mode == "computer" else "🎉 GREEN WINS!"
        buttons.append([InlineKeyboardButton("🔄 New Game", callback_data="ludo_new")])
        caption = f"{winner_text}\n{caption}"
    elif game.waiting_for_move and game.turn == 0:
        valid = game.get_valid_moves(0, game.dice_value)
        row = []
        for t in valid:
            row.append(InlineKeyboardButton(f"Token {t+1}", callback_data=f"move_{t}", style=ButtonStyle.SUCCESS))
        if row: buttons.append(row)
    elif game.waiting_for_move and game.turn == 1 and game.mode == "2player":
        valid = game.get_valid_moves(1, game.dice_value)
        row = []
        for t in valid:
            row.append(InlineKeyboardButton(f"Token {t+1}", callback_data=f"move_{t}", style=ButtonStyle.DANGER))
        if row: buttons.append(row)
    else:
        btn_style = ButtonStyle.SUCCESS if game.turn == 0 else ButtonStyle.DANGER
        buttons.append([InlineKeyboardButton("🎲 Roll Dice", callback_data="ludo_roll", style=btn_style)])
    
    kb = InlineKeyboardMarkup(buttons) if buttons else None
    
    try:
        if hasattr(obj, 'edit_message_media') and not is_new:
            await obj.edit_message_media(InputMediaPhoto(media=img_buf, caption=caption, parse_mode=ParseMode.MARKDOWN), reply_markup=kb)
        else:
            msg = await obj.reply_photo(photo=img_buf, caption=caption, reply_markup=kb, parse_mode=ParseMode.MARKDOWN)
            game.message_id = msg.id
    except Exception as e:
        logger.error(f"Send error: {e}")

@app.on_message(filters.command(["start", "help"]))
async def cmd_help(client: Client, message: Message):
    text = (
        "🎮 *Axiom Ludo Bot*\n\n"
        "*Commands:*\n"
        "/newludo - Start new game\n"
        "/computer - Play vs Computer\n"
        "/join - Join existing game\n"
        "/help - Show this help\n\n"
        "*How to Play:*\n"
        "1. Roll dice (need 6 to start)\n"
        "2. Select token to move\n"
        "3. Reach home before opponent!"
    )
    await message.reply_text(text, parse_mode=ParseMode.MARKDOWN)

@app.on_message(filters.command("newludo"))
async def cmd_newludo(client: Client, message: Message):
    chat_id = message.chat.id
    buttons = [
        [InlineKeyboardButton("🤖 Play vs Computer", callback_data="mode_computer")],
        [InlineKeyboardButton("👥 2 Player Mode", callback_data="mode_2player")]
    ]
    kb = InlineKeyboardMarkup(buttons)
    await message.reply_text("🎮 *Select Game Mode:*\n\nComputer = Play alone\n2 Player = Friend joins with /join", reply_markup=kb, parse_mode=ParseMode.MARKDOWN)

@app.on_message(filters.command("computer"))
async def cmd_computer(client: Client, message: Message):
    chat_id = message.chat.id
    game = LudoGame(chat_id, "computer")
    game.players[0] = message.from_user.id
    active_games[chat_id] = game
    await send_ludo_update(message, game, "🎮 Game Started! You are RED. Click 'Roll Dice' to begin.", is_new=True)

@app.on_message(filters.command("join"))
async def cmd_join(client: Client, message: Message):
    chat_id = message.chat.id
    if chat_id not in active_games:
        return await message.reply_text("❌ No active game! Use /newludo first")
    
    game = active_games[chat_id]
    if game.mode != "2player":
        return await message.reply_text("❌ This is a computer game!")
    if game.players[1] is not None:
        return await message.reply_text("❌ Game already full!")
    
    game.players[1] = message.from_user.id
    await message.reply_text("✅ Joined as GREEN! Red player starts.")

@app.on_callback_query(filters.regex("^mode_"))
async def mode_callback(client: Client, query: CallbackQuery):
    chat_id = query.message.chat.id
    mode = query.data.split("_")[1]
    game = LudoGame(chat_id, mode)
    game.players[0] = query.from_user.id
    active_games[chat_id] = game
    await query.message.delete()
    await send_ludo_update(query.message, game, f"🎮 {mode.upper()} Mode Started! You are RED.", is_new=True)
    await query.answer()

@app.on_callback_query(filters.regex("^ludo_"))
async def ludo_callback(client: Client, query: CallbackQuery):
    chat_id = query.message.chat.id
    if chat_id not in active_games:
        return await query.answer("No active game!", show_alert=True)
    
    game = active_games[chat_id]
    data = query.data
    
    if data == "ludo_new":
        await query.message.reply_text("Use /newludo to start fresh game")
        await query.answer()
        return
    
    if data == "ludo_roll":
        if game.turn != 0 or game.waiting_for_move:
            return await query.answer("Not your turn!", show_alert=True)
        
        dice = game.roll_dice()
        valid = game.get_valid_moves(0, dice)
        
        if not valid:
            msg = f"🎲 Rolled {dice}. No valid moves! "
            if dice != 6:
                msg += "Turn skipped."
                game.turn = 1
                game.waiting_for_move = False
                await send_ludo_update(query.message, game, msg)
                if game.mode == "computer":
                    await handle_cpu_turn(query.message, game)
            else:
                msg += "Roll again!"
                await send_ludo_update(query.message, game, msg)
        elif len(valid) == 1 and dice != 6:
            game.move_token(0, valid[0], dice)
            msg = f"🎲 {dice}. Moved Token {valid[0]+1}."
            if game.winner:
                pass
            else:
                game.turn = 1
            await send_ludo_update(query.message, game, msg)
            if game.turn == 1 and game.mode == "computer":
                await handle_cpu_turn(query.message, game)
        else:
            game.waiting_for_move = True
            await send_ludo_update(query.message, game, f"🎲 Rolled {dice}. Select token!")
    
    await query.answer()

@app.on_callback_query(filters.regex("^move_"))
async def move_callback(client: Client, query: CallbackQuery):
    chat_id = query.message.chat.id
    if chat_id not in active_games:
        return
    
    game = active_games[chat_id]
    data = query.data
    token_idx = int(data.split("_")[1])
    
    if not game.waiting_for_move:
        return await query.answer("Wait for your turn!", show_alert=True)
    
    game.move_token(game.turn, token_idx, game.dice_value)
    msg = f"✅ Moved Token {token_idx+1}."
    
    if game.winner:
        pass
    elif game.dice_value != 6:
        game.turn = 1
    
    game.waiting_for_move = False
    await send_ludo_update(query.message, game, msg)
    
    if game.turn == 1 and not game.winner and game.mode == "computer":
        await handle_cpu_turn(query.message, game)
    
    await query.answer()

async def handle_cpu_turn(msg_obj, game: LudoGame):
    await asyncio.sleep(1.5)
    
    if game.turn != 1:
        return
    
    dice = game.roll_dice()
    valid = game.get_valid_moves(1, dice)
    
    if not valid:
        msg = f"🤖 CPU rolled {dice}. No moves. Your turn!"
        game.turn = 0
        await send_ludo_update(msg_obj, game, msg)
        return
    
    best_move = valid[0]
    for t in valid:
        pos = game.tokens[1][t]
        if pos + dice == 58:
            best_move = t
            break
        if pos == -1:
            best_move = t
    
    game.move_token(1, best_move, dice)
    msg = f"🤖 CPU rolled {dice}. Moved Token {best_move+1}."
    
    if game.winner:
        pass
    elif dice != 6:
        game.turn = 0
    
    await send_ludo_update(msg_obj, game, msg)

if __name__ == "__main__":
    logger.info("🚀 Axiom Ludo Bot V2 Starting...")
    app.run()
