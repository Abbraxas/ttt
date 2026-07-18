#!/usr/bin/env python3
"""
Axiom Ludo Bot V4 - FINAL FIXED (No Font/Emoji Crashes)
"""

import os
import sys
import random
import logging
import io
import asyncio
from typing import Dict, Optional, List

from pyrogram import Client, filters
from pyrogram.types import Message, InlineKeyboardButton, InlineKeyboardMarkup, CallbackQuery, InputMediaPhoto
from pyrogram.enums import ButtonStyle, ParseMode
from PIL import Image, ImageDraw, ImageFont
import redis
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(format='%(asctime)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

try:
    API_ID = int(os.getenv("API_ID", 0))
    API_HASH = os.getenv("API_HASH", "")
    BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
    if not all([API_ID, API_HASH, BOT_TOKEN]):
        sys.exit(1)
except:
    sys.exit(1)

app = Client("ludo_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)

# --- LOAD FONTS GLOBALLY (Fixes UnboundLocalError & UnicodeError) ---
try:
    FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 24)
    FONT_SMALL = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 16)
except Exception:
    FONT = ImageFont.load_default()
    FONT_SMALL = ImageFont.load_default()

games: Dict[int, dict] = {}

# --- LUDO PATH & BASES ---
# Simplified 15x15 grid coordinates
PATH = []
# Red start to top
for c in range(1, 6): PATH.append((6, c))
PATH.extend([(5,6),(4,6),(3,6),(2,6),(1,6),(0,6),(0,7),(0,8)])
# Top to Green
for r in range(1, 6): PATH.append((r, 8))
PATH.extend([(6,9),(6,10),(6,11),(6,12),(6,13),(6,14),(7,14),(8,14)])
# Green to right
for c in range(13, 8, -1): PATH.append((8, c))
PATH.extend([(9,8),(10,8),(11,8),(12,8),(13,8),(14,8),(14,7),(14,6)])
# Right to bottom
for r in range(13, 8, -1): PATH.append((r, 6))
PATH.extend([(8,5),(8,4),(8,3),(8,2),(8,1),(8,0),(7,0),(6,0)])

HOME_RED = [(7,i) for i in range(1,7)]
HOME_GREEN = [(7,i) for i in range(13,7,-1)]
BASE_R = [(1,1),(1,4),(4,1),(4,4)]
BASE_G = [(10,10),(10,13),(13,10),(13,13)]

class Game:
    def __init__(self, cid, mode="cpu"):
        self.cid = cid
        self.mode = mode
        self.turn = 0 # 0 = Red (Player), 1 = Green (CPU/P2)
        self.dice = 0
        self.waiting = False
        self.winner = None
        self.tokens = {0: [-1]*4, 1: [-1]*4}
        self.msg_id = None

def draw_board(g: Game) -> io.BytesIO:
    img = Image.new('RGB', (600, 600), '#1a1a2e')
    d = ImageDraw.Draw(img)
    cell = 600//15
    
    # Draw Grid Background
    for i in range(16):
        for j in range(16):
            color = '#16213e' if (i+j)%2==0 else '#0f3460'
            d.rectangle([j*cell, i*cell, (j+1)*cell, (i+1)*cell], fill=color)
    
    # Bases
    d.rectangle([0,0,6*cell,6*cell], fill='#e94560', outline='#ff6b6b', width=4)
    d.rectangle([9*cell,9*cell,15*cell,15*cell], fill='#533483', outline='#a55eea', width=4)
    
    # Paths
    for r,c in PATH:
        d.rectangle([c*cell+2, r*cell+2, (c+1)*cell-2, (r+1)*cell-2], fill='#fff', outline='#ddd')
    
    # Home stretches
    for r,c in HOME_RED:
        d.rectangle([c*cell+2, r*cell+2, (c+1)*cell-2, (r+1)*cell-2], fill='#ff6b6b')
    for r,c in HOME_GREEN:
        d.rectangle([c*cell+2, r*cell+2, (c+1)*cell-2, (r+1)*cell-2], fill='#a55eea')
    
    # Center
    d.rectangle([6*cell,6*cell,9*cell,9*cell], fill='#ffd93d', outline='#ff6b6b', width=4)
    
    # Draw Tokens
    for p in [0,1]:
        color = '#ff0000' if p==0 else '#00ff00'
        for i,pos in enumerate(g.tokens[p]):
            if pos == -1:
                y,x = BASE_R[i] if p==0 else BASE_G[i]
            elif pos >= 56:
                continue
            else:
                y,x = PATH[pos]
            
            cx,cy = x*cell+cell//2, y*cell+cell//2
            # Shadow
            d.ellipse([cx-18, cy-18, cx+22, cy+22], fill='#000')
            # Main
            d.ellipse([cx-20, cy-20, cx+20, cy+20], fill=color, outline='#fff', width=3)
            # Number (Using loaded font)
            d.text((cx-8, cy-12), str(i+1), fill='#fff', font=FONT_SMALL)
    
    # Turn Indicator (NO EMOJIS to prevent crash)
    turn_text = "RED TURN" if g.turn==0 else "CPU TURN" if g.mode=="cpu" else "P2 TURN"
    turn_color = '#ff0000' if g.turn==0 else '#00ff00'
    d.text((10, 10), turn_text, fill=turn_color, font=FONT)
    
    if g.dice > 0:
        d.text((10, 40), f"DICE: {g.dice}", fill='#fff', font=FONT)
    
    buf = io.BytesIO()
    img.save(buf, 'PNG')
    buf.seek(0)
    return buf

async def update_msg(obj, g: Game, text: str, edit=True):
    img = draw_board(g)
    btns = []
    
    if g.winner is not None:
        btns.append([InlineKeyboardButton("New Game", callback_data="new")])
    elif g.waiting and g.turn == 0:
        moves = [i for i in range(4) if g.tokens[0][i] != 56 and (g.tokens[0][i]==-1 and g.dice==6 or g.tokens[0][i]!=-1 and g.tokens[0][i]+g.dice<57)]
        for m in moves:
            btns.append([InlineKeyboardButton(f"Token {m+1}", callback_data=f"m{m}", style=ButtonStyle.SUCCESS)])
    elif g.waiting and g.turn == 1 and g.mode != "cpu":
        moves = [i for i in range(4) if g.tokens[1][i] != 56 and (g.tokens[1][i]==-1 and g.dice==6 or g.tokens[1][i]!=-1 and g.tokens[1][i]+g.dice<57)]
        for m in moves:
            btns.append([InlineKeyboardButton(f"Token {m+1}", callback_data=f"m{m}", style=ButtonStyle.DANGER)])
    else:
        style = ButtonStyle.SUCCESS if g.turn==0 else ButtonStyle.DANGER
        btns.append([InlineKeyboardButton("Roll Dice", callback_data="roll", style=style)])
    
    kb = InlineKeyboardMarkup(btns) if btns else None
    
    try:
        if edit and hasattr(obj, 'edit_message_media') and g.msg_id:
            await obj.edit_message_media(InputMediaPhoto(media=img, caption=text), reply_markup=kb)
        else:
            msg = await obj.reply_photo(photo=img, caption=text, reply_markup=kb)
            g.msg_id = msg.id
    except Exception as e:
        logger.error(f"Send error: {e}")

@app.on_message(filters.command(["start", "ludo"]))
async def start(client: Client, message: Message):
    g = Game(message.chat.id, "cpu")
    games[message.chat.id] = g
    await update_msg(message, g, "Ludo Started! You are RED.\nTap Roll Dice to begin.", edit=False)

@app.on_callback_query(filters.regex("^(roll|m\\d+|new)$"))
async def cb(client: Client, q: CallbackQuery):
    cid = q.message.chat.id
    if cid not in games:
        return await q.answer("No game!", show_alert=True)
    
    g = games[cid]
    
    if q.data == "new":
        g = Game(cid, "cpu")
        games[cid] = g
        await q.message.delete()
        await update_msg(q.message, g, "New Game! Roll dice.", edit=False)
        return await q.answer()
    
    if q.data == "roll" and g.turn == 0 and not g.waiting:
        g.dice = random.randint(1,6)
        moves = [i for i in range(4) if g.tokens[0][i] != 56 and (g.tokens[0][i]==-1 and g.dice==6 or g.tokens[0][i]!=-1 and g.tokens[0][i]+g.dice<57)]
        
        if not moves:
            await update_msg(q.message, g, f"Dice: {g.dice} - No moves! Turn skipped.")
            if g.dice != 6:
                g.turn = 1
                await cpu_turn(q.message, g)
            else:
                await update_msg(q.message, g, f"Dice: {g.dice} - Roll again!")
        elif len(moves) == 1 and g.dice != 6:
            g.tokens[0][moves[0]] = 0 if g.tokens[0][moves[0]]==-1 else g.tokens[0][moves[0]]+g.dice
            g.turn = 1
            await update_msg(q.message, g, f"Moved Token {moves[0]+1}")
            await cpu_turn(q.message, g)
        else:
            g.waiting = True
            await update_msg(q.message, g, f"Dice: {g.dice} - Select token!")
    
    elif q.data.startswith("m") and g.waiting and g.turn == 0:
        t = int(q.data[1])
        if g.tokens[0][t] == -1:
            g.tokens[0][t] = 0
        else:
            g.tokens[0][t] += g.dice
        
        g.waiting = False
        if g.dice != 6:
            g.turn = 1
            await update_msg(q.message, g, f"Token {t+1} moved!")
            await cpu_turn(q.message, g)
        else:
            await update_msg(q.message, g, f"Token {t+1} moved! Roll again.")
    
    await q.answer()

async def cpu_turn(msg, g: Game):
    await asyncio.sleep(1)
    if g.turn != 1: return
    
    g.dice = random.randint(1,6)
    moves = [i for i in range(4) if g.tokens[1][i] != 56 and (g.tokens[1][i]==-1 and g.dice==6 or g.tokens[1][i]!=-1 and g.tokens[1][i]+g.dice<57)]
    
    if not moves:
        g.turn = 0
        await update_msg(msg, g, f"CPU rolled {g.dice} - No moves. Your turn!")
    else:
        best = moves[0]
        for m in moves:
            if g.tokens[1][m] == -1: best = m; break
        g.tokens[1][best] = 0 if g.tokens[1][best]==-1 else g.tokens[1][best]+g.dice
        g.turn = 0 if g.dice != 6 else 1
        await update_msg(msg, g, f"CPU rolled {g.dice}, moved Token {best+1}" + (" - Roll again!" if g.dice==6 else ". Your turn!"))
        if g.turn == 1:
            await cpu_turn(msg, g)

if __name__ == "__main__":
    logger.info("Ludo Bot V4 Started")
    app.run()
