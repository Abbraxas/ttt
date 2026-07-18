#!/usr/bin/env python3
"""
Axiom Ludo Bot - V1 (2 Player vs Computer)
Features: Image Board, Dice Roll, Token Move, Basic AI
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

active_games: Dict[int, dict] = {} # chat_id -> game_state

# --- LUDO LOGIC ---
PATH_COORDS = [
    # Red Path Start (Index 0) to End (Index 51)
    (6,1),(6,2),(6,3),(6,4),(6,5), (5,6),(4,6),(3,6),(2,6),(1,6),(0,6),
    (0,7),(0,8), (1,8),(2,8),(3,8),(4,8),(5,8), (6,9),(6,10),(6,11),(6,12),(6,13),(6,14),
    (7,14),(8,14), (8,13),(8,12),(8,11),(8,10),(8,9), (9,8),(10,8),(11,8),(12,8),(13,8),(14,8),
    (14,7),(14,6), (13,6),(12,6),(11,6),(10,6),(9,6), (8,5),(8,4),(8,3),(8,2),(8,1),(8,0),
    (7,0),(6,0)
]

HOME_STRETCH_RED = [(7,1),(7,2),(7,3),(7,4),(7,5),(7,6)] # Final goal at (7,6)
HOME_STRETCH_GREEN = [(7,13),(7,12),(7,11),(7,10),(7,9),(7,8)] # Final goal at (7,8)

BASE_RED = [(1,1),(1,4),(4,1),(4,4)]
BASE_GREEN = [(10,10),(10,13),(13,10),(13,13)]

class LudoGame:
    def __init__(self, chat_id: int):
        self.chat_id = chat_id
        self.turn = 0 # 0 = Red (Player), 1 = Green (Computer)
        self.dice_value = 0
        self.waiting_for_move = False
        self.winner = None
        
        # Tokens: -1 = Base, 0-51 = Track, 52-57 = Home Stretch, 58 = Finished
        self.tokens = {
            0: [-1, -1, -1, -1], # Red
            1: [-1, -1, -1, -1]  # Green
        }
        
    def roll_dice(self):
        self.dice_value = random.randint(1, 6)
        return self.dice_value
    
    def get_valid_moves(self, player: int, dice: int) -> List[int]:
        valid = []
        for i in range(4):
            pos = self.tokens[player][i]
            if pos == 58: continue # Already finished
            
            if pos == -1: # In base
                if dice == 6: valid.append(i)
            else:
                new_pos = pos + dice
                # Check home stretch entry
                start_idx = 0 if player == 0 else 26
                path_len = 52
                
                # Calculate relative progress
                current_progress = (pos - start_idx) % path_len if pos < 52 else 52 + (pos - 52)
                
                if current_progress + dice > 56: # Overshoot home
                    continue
                    
                if current_progress + dice == 56: # Exact finish
                    valid.append(i)
                elif current_progress + dice < 51: # Normal move
                    valid.append(i)
                elif current_progress >= 51 and current_progress + dice <= 56: # Home stretch
                    valid.append(i)
                    
        return valid
    
    def move_token(self, player: int, token_idx: int, dice: int):
        pos = self.tokens[player][token_idx]
        
        if pos == -1: # Move out of base
            self.tokens[player][token_idx] = 0 if player == 0 else 26
        else:
            self.tokens[player][token_idx] += dice
            
            # Check capture (Only on main track 0-51)
            new_pos = self.tokens[player][token_idx]
            if new_pos < 52:
                opponent = 1 - player
                for i in range(4):
                    opp_pos = self.tokens[opponent][i]
                    if opp_pos == new_pos and opp_pos not in [0, 8, 13, 21, 26, 34, 39, 47]: # Safe spots excluded
                        self.tokens[opponent][i] = -1 # Send back to base
                        logger.info(f"Capture! Player {player} captured Player {opponent}'s token")
        
        # Check win condition
        if all(t >= 58 for t in self.tokens[player]):
            self.winner = player
            
    def is_finished(self, player: int, token_idx: int):
        return self.tokens[player][token_idx] >= 58

# --- IMAGE GENERATION ---
def draw_ludo_board(game: LudoGame) -> io.BytesIO:
    size = 600
    cell = size // 15
    img = Image.new('RGB', (size, size), '#f0f0f0')
    draw = ImageDraw.Draw(img)
    
    # Draw Grid Lines
    for i in range(16):
        draw.line([(i*cell, 0), (i*cell, size)], fill='#ccc', width=1)
        draw.line([(0, i*cell), (size, i*cell)], fill='#ccc', width=1)
        
    # Color Bases
    draw.rectangle([0, 0, 6*cell, 6*cell], fill='#ffcccc') # Red Base BG
    draw.rectangle([9*cell, 9*cell, 15*cell, 15*cell], fill='#ccffcc') # Green Base BG
    
    # Color Paths (Simplified visual)
    for r, c in PATH_COORDS:
        draw.rectangle([c*cell+1, r*cell+1, (c+1)*cell-1, (r+1)*cell-1], fill='#fff', outline='#ddd')
        
    # Color Home Stretches
    for r, c in HOME_STRETCH_RED:
        draw.rectangle([c*cell+1, r*cell+1, (c+1)*cell-1, (r+1)*cell-1], fill='#ff9999')
    for r, c in HOME_STRETCH_GREEN:
        draw.rectangle([c*cell+1, r*cell+1, (c+1)*cell-1, (r+1)*cell-1], fill='#99ff99')
        
    # Draw Center Star/Goal
    draw.polygon([(6*cell,6*cell), (9*cell,6*cell), (7.5*cell, 7.5*cell)], fill='#ffff99')
    draw.polygon([(6*cell,9*cell), (9*cell,9*cell), (7.5*cell, 7.5*cell)], fill='#ffff99')
    draw.polygon([(6*cell,6*cell), (6*cell,9*cell), (7.5*cell, 7.5*cell)], fill='#ffff99')
    draw.polygon([(9*cell,6*cell), (9*cell,9*cell), (7.5*cell, 7.5*cell)], fill='#ffff99')
    
    # Draw Tokens
    colors = ['#ff0000', '#00aa00']
    for p in [0, 1]:
        for i, pos in enumerate(game.tokens[p]):
            x, y = 0, 0
            if pos == -1:
                x, y = BASE_RED[i] if p == 0 else BASE_GREEN[i]
            elif pos >= 58:
                continue # Finished tokens hidden or stacked in center
            elif pos > 51: # Home stretch
                idx = pos - 52
                if idx < len(HOME_STRETCH_RED):
                    x, y = HOME_STRETCH_RED[idx] if p == 0 else HOME_STRETCH_GREEN[idx]
                else:
                    continue
            else: # Main track
                x, y = PATH_COORDS[pos]
                
            # Offset multiple tokens on same spot
            offset_x = (i * 5) - 10
            offset_y = (i * 5) - 10
            
            cx = x * cell + cell//2 + offset_x
            cy = y * cell + cell//2 + offset_y
            
            draw.ellipse([cx-15, cy-15, cx+15, cy+15], fill=colors[p], outline='#000', width=2)
            draw.text((cx-5, cy-8), str(i+1), fill='white')
            
    # Highlight Current Turn
    turn_color = '#ff0000' if game.turn == 0 else '#00aa00'
    draw.text((10, 10), f"TURN: {'RED (YOU)' if game.turn == 0 else 'GREEN (CPU)'}", fill=turn_color)
    if game.dice_value > 0:
        draw.text((10, 40), f"DICE: {game.dice_value}", fill='#000')
        
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    buf.seek(0)
    return buf

# --- HANDLERS ---
@app.on_message(filters.command("ludo"))
async def start_ludo(client: Client, message: Message):
    chat_id = message.chat.id
    game = LudoGame(chat_id)
    active_games[chat_id] = game
    
    await send_ludo_update(message, game, "🎮 Ludo Started! You are RED. Click 'Roll Dice' to begin.")

async def send_ludo_update(obj, game: LudoGame, caption: str):
    img_buf = draw_ludo_board(game)
    
    buttons = []
    if game.winner:
        buttons.append([InlineKeyboardButton("🔄 Play Again", callback_data="ludo_restart")])
    elif game.waiting_for_move and game.turn == 0:
        valid = game.get_valid_moves(0, game.dice_value)
        row = []
        for t in valid:
            row.append(InlineKeyboardButton(f"Token {t+1}", callback_data=f"move_{t}"))
        if row: buttons.append(row)
    else:
        buttons.append([InlineKeyboardButton("🎲 Roll Dice", callback_data="ludo_roll")])
        
    kb = InlineKeyboardMarkup(buttons)
    
    try:
        if hasattr(obj, 'edit_message_media'):
            await obj.edit_message_media(InputMediaPhoto(media=img_buf, caption=caption, parse_mode=ParseMode.MARKDOWN), reply_markup=kb)
        else:
            await obj.reply_photo(photo=img_buf, caption=caption, reply_markup=kb, parse_mode=ParseMode.MARKDOWN)
    except Exception as e:
        logger.error(f"Send error: {e}")

@app.on_callback_query(filters.regex("^ludo_"))
async def ludo_callback(client: Client, query: CallbackQuery):
    chat_id = query.message.chat.id
    if chat_id not in active_games:
        return await query.answer("No active game! Use /ludo")
        
    game = active_games[chat_id]
    data = query.data
    
    if data == "ludo_restart":
        game = LudoGame(chat_id)
        active_games[chat_id] = game
        await send_ludo_update(query.message, game, "🎮 New Game! Your turn.")
        return
        
    if data == "ludo_roll":
        if game.turn != 0 or game.waiting_for_move:
            return await query.answer("Not your turn!", show_alert=True)
            
        dice = game.roll_dice()
        valid = game.get_valid_moves(0, dice)
        
        if not valid:
            msg = f"🎲 Rolled {dice}. No valid moves! Turn skipped."
            game.turn = 1
            game.waiting_for_move = False
            await send_ludo_update(query.message, game, msg)
            await handle_computer_turn(query.message, game)
        elif len(valid) == 1:
            # Auto move if only one option
            game.move_token(0, valid[0], dice)
            msg = f" Rolled {dice}. Moved Token {valid[0]+1}."
            if dice != 6: game.turn = 1
            await send_ludo_update(query.message, game, msg)
            if game.turn == 1: await handle_computer_turn(query.message, game)
        else:
            game.waiting_for_move = True
            await send_ludo_update(query.message, game, f" Rolled {dice}. Select a token to move!")
            
    await query.answer()

@app.on_callback_query(filters.regex("^move_"))
async def move_callback(client: Client, query: CallbackQuery):
    chat_id = query.message.chat.id
    if chat_id not in active_games: return
    
    game = active_games[chat_id]
    if not game.waiting_for_move or game.turn != 0:
        return await query.answer("Wait for your turn!", show_alert=True)
        
    token_idx = int(data.split("_")[1])
    game.move_token(0, token_idx, game.dice_value)
    
    msg = f"Moved Token {token_idx+1}."
    if game.winner:
        msg = " YOU WIN! Congratulations!"
    elif game.dice_value != 6:
        game.turn = 1
        
    game.waiting_for_move = False
    await send_ludo_update(query.message, game, msg)
    
    if game.turn == 1 and not game.winner:
        await handle_computer_turn(query.message, game)
        
    await query.answer()

async def handle_computer_turn(msg_obj, game: LudoGame):
    await asyncio.sleep(1.5) # Simulate thinking
    
    dice = game.roll_dice()
    valid = game.get_valid_moves(1, dice)
    
    if not valid:
        msg = f"🤖 CPU rolled {dice}. No moves. Your turn!"
        game.turn = 0
        await send_ludo_update(msg_obj, game, msg)
        return
        
    # Simple AI: Prioritize finishing > capturing > moving out > advancing
    best_move = valid[0]
    for t in valid:
        pos = game.tokens[1][t]
        if pos + dice == 58: # Finishing
            best_move = t; break
        if pos == -1: # Moving out
            best_move = t
            
    game.move_token(1, best_move, dice)
    msg = f"🤖 CPU rolled {dice}. Moved Token {best_move+1}."
    
    if game.winner:
        msg = "💀 CPU WINS! Better luck next time."
    elif dice != 6:
        game.turn = 0
        
    await send_ludo_update(msg_obj, game, msg)

if __name__ == "__main__":
    logger.info(" Axiom Ludo Bot Starting...")
    app.run()
