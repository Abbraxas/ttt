#!/usr/bin/env python3
"""
Axiom Ludo Bot - INLINE MODE + GROUP CHAT
Real players, dice roll in chat, UNO-style turns
"""

import os
import random
import logging
import io
from typing import Dict, List, Optional

from pyrogram import Client, filters
from pyrogram.types import (
    Message, InlineKeyboardButton, InlineKeyboardMarkup, 
    CallbackQuery, InputMediaPhoto, InlineQuery, InlineQueryResultPhoto
)
from pyrogram.enums import ParseMode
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
except:
    exit(1)

app = Client("ludo_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)

# Load font
try:
    FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 24)
except:
    FONT = ImageFont.load_default()

games: Dict[str, dict] = {}  # game_id -> game_data

# LUDO PATH (52 steps clockwise)
PATH = []
for c in range(1, 6): PATH.append((6, c))
PATH.extend([(5,6),(4,6),(3,6),(2,6),(1,6),(0,6),(0,7),(0,8)])
for r in range(1, 6): PATH.append((r, 8))
PATH.extend([(6,9),(6,10),(6,11),(6,12),(6,13),(6,14),(7,14),(8,14)])
for c in range(13, 8, -1): PATH.append((8, c))
PATH.extend([(9,8),(10,8),(11,8),(12,8),(13,8),(14,8),(14,7),(14,6)])
for r in range(13, 8, -1): PATH.append((r, 6))
PATH.extend([(8,5),(8,4),(8,3),(8,2),(8,1),(8,0),(7,0),(6,0)])

HOME_RED = [(7,i) for i in range(1,7)]
HOME_GREEN = [(7,i) for i in range(13,7,-1)]
BASE_R = [(1,1),(1,4),(4,1),(4,4)]
BASE_G = [(10,10),(10,13),(13,10),(13,13)]
SAFE = {0, 8, 13, 21, 26, 34, 39, 47}

class LudoGame:
    def __init__(self, game_id: str):
        self.id = game_id
        self.players = {}  # 0: user_id, 1: user_id
        self.turn = 0  # 0 = Red, 1 = Green
        self.dice = 0
        self.waiting_token = False
        self.winner = None
        self.tokens = {0: [-1]*4, 1: [-1]*4}
        self.message_id = None
        self.chat_id = None
    
    def roll(self) -> int:
        self.dice = random.randint(1, 6)
        return self.dice
    
    def valid_moves(self, player: int) -> List[int]:
        moves = []
        for i in range(4):
            pos = self.tokens[player][i]
            if pos == 58: continue
            if pos == -1:
                if self.dice == 6: moves.append(i)
            else:
                start = 0 if player == 0 else 26
                prog = (pos - start) % 52 if pos < 52 else 52 + (pos - 52)
                if prog + self.dice <= 57: moves.append(i)
        return moves
    
    def move(self, player: int, token: int):
        pos = self.tokens[player][token]
        if pos == -1:
            self.tokens[player][token] = 0 if player == 0 else 26
        else:
            new_pos = pos + self.dice
            if player == 0:
                if new_pos <= 51:
                    self.tokens[player][token] = new_pos
                    if new_pos not in SAFE and new_pos < 52:
                        for i in range(4):
                            if self.tokens[1][i] == new_pos:
                                self.tokens[1][i] = -1
                else:
                    self.tokens[player][token] = 52 + (new_pos - 52)
            else:
                if pos < 52:
                    if new_pos > 51:
                        self.tokens[player][token] = 52 + (new_pos - 52)
                    else:
                        self.tokens[player][token] = new_pos
                        if new_pos not in SAFE:
                            for i in range(4):
                                if self.tokens[0][i] == new_pos:
                                    self.tokens[0][i] = -1
                else:
                    if new_pos <= 57:
                        self.tokens[player][token] = new_pos
        
        if all(t == 58 for t in self.tokens[player]):
            self.winner = player

def draw_board(g: LudoGame) -> io.BytesIO:
    img = Image.new('RGB', (600, 600), '#fff')
    d = ImageDraw.Draw(img)
    cell = 600 // 15
    
    # Grid
    for i in range(16):
        d.line([(i*cell, 0), (i*cell, 600)], fill='#ddd')
        d.line([(0, i*cell), (600, i*cell)], fill='#ddd')
    
    # Bases
    d.rectangle([0, 0, 6*cell, 6*cell], fill='#ffb3b3', outline='#f00', width=3)
    d.rectangle([9*cell, 9*cell, 15*cell, 15*cell], fill='#b3ffb3', outline='#0a0', width=3)
    
    # Paths
    for r, c in PATH:
        d.rectangle([c*cell+1, r*cell+1, (c+1)*cell-1, (r+1)*cell-1], fill='#fff', outline='#ccc')
    
    # Homes
    for r, c in HOME_RED:
        d.rectangle([c*cell+1, r*cell+1, (c+1)*cell-1, (r+1)*cell-1], fill='#f99')
    for r, c in HOME_GREEN:
        d.rectangle([c*cell+1, r*cell+1, (c+1)*cell-1, (r+1)*cell-1], fill='#9f9')
    
    # Center
    d.rectangle([6*cell, 6*cell, 9*cell, 9*cell], fill='#ff9', outline='#fc0', width=3)
    
    # Tokens
    for p in [0, 1]:
        color = '#f00' if p == 0 else '#0a0'
        for i, pos in enumerate(g.tokens[p]):
            if pos == 58: continue
            if pos == -1:
                y, x = BASE_R[i] if p == 0 else BASE_G[i]
            elif pos >= 52:
                idx = pos - 52
                y, x = HOME_RED[idx] if p == 0 else HOME_GREEN[idx]
            else:
                y, x = PATH[pos]
            
            cx, cy = x * cell + cell//2, y * cell + cell//2
            d.ellipse([cx-18, cy-18, cx+18, cy+18], fill=color, outline='#000', width=2)
            d.text((cx-5, cy-10), str(i+1), fill='#fff', font=FONT)
    
    # Turn indicator
    turn = "RED TURN" if g.turn == 0 else "GREEN TURN"
    d.text((10, 10), turn, fill='#f00' if g.turn == 0 else '#0a0', font=FONT)
    if g.dice > 0:
        d.text(400, 10, f"DICE: {g.dice}", fill='#000', font=FONT)
    
    buf = io.BytesIO()
    img.save(buf, 'PNG')
    buf.seek(0)
    return buf

@app.on_inline_query()
async def inline_query(client: Client, query: InlineQuery):
    """Handle inline query - Create new game"""
    game_id = f"ludo_{query.from_user.id}_{random.randint(1000,9999)}"
    game = LudoGame(game_id)
    game.players[0] = query.from_user.id
    games[game_id] = game
    
    text = (
        f"🎮 **NEW LUDO GAME**\n"
        f"Game ID: `{game_id}`\n\n"
        f"🔴 **Red (Player 1):** {query.from_user.mention}\n"
        f"🟢 **Green (Player 2):** Waiting...\n\n"
        f"**How to play:**\n"
        f"1. Share this in a group\n"
        f"2. Second player clicks Join\n"
        f"3. Type `/roll` to roll dice\n"
        f"4. Type token number (1-4) to move"
    )
    
    img = draw_board(game)
    
    button = InlineKeyboardMarkup([[
        InlineKeyboardButton("🟢 Join as Green", callback_data=f"join_{game_id}")
    ]])
    
    results = [
        InlineQueryResultPhoto(
            id=game_id,
            photo_url="attachment://ludo.png",
            thumb_url="attachment://ludo.png",
            title="Start Ludo Game",
            description="Click to create new Ludo game",
            caption=text,
            reply_markup=button
        )
    ]
    
    await query.answer(results, cache_time=0)

@app.on_callback_query(filters.regex("^join_"))
async def join_game(client: Client, query: CallbackQuery):
    """Second player joins"""
    game_id = query.data.split("_")[1]
    if game_id not in games:
        return await query.answer("Game not found!", show_alert=True)
    
    game = games[game_id]
    if game.players.get(1):
        return await query.answer("Game already full!", show_alert=True)
    
    game.players[1] = query.from_user.id
    game.chat_id = query.message.chat.id
    
    text = (
        f"🎮 **LUDO GAME STARTED!**\n"
        f"🔴 Red: {await client.get_users(game.players[0])}\n"
        f"🟢 Green: {query.from_user.mention}\n\n"
        f"🎲 **Red's turn!** Type `/roll` to begin."
    )
    
    await query.message.edit_caption(caption=text, reply_markup=None)
    await query.answer("✅ Joined as Green! Red starts.")

@app.on_message(filters.command("roll"))
async def roll_command(client: Client, message: Message):
    """Roll dice command"""
    chat_id = message.chat.id
    
    # Find active game in this chat
    game = None
    for g in games.values():
        if g.chat_id == chat_id and g.winner is None:
            game = g
            break
    
    if not game:
        return await message.reply("❌ No active game found!")
    
    if message.from_user.id != game.players[game.turn]:
        return await message.reply(f"⛔ Not your turn! {['Red', 'Green'][game.turn]}'s turn.")
    
    if game.waiting_token:
        return await message.reply("⏳ Select a token first! Type 1, 2, 3, or 4")
    
    dice = game.roll()
    moves = game.valid_moves(game.turn)
    
    player_name = "Red" if game.turn == 0 else "Green"
    
    if not moves:
        text = (
            f" **{player_name} rolled {dice}**\n"
            f"❌ No valid moves! "
        )
        if dice != 6:
            text += "Turn skipped.\n\n"
            game.turn = 1 - game.turn
            next_player = "Red" if game.turn == 0 else "Green"
            text += f"➡️ **{next_player}'s turn** - Type `/roll`"
        else:
            text += "Roll again!\n\n➡️ Type `/roll` again"
        
        img = draw_board(game)
        await message.reply_photo(photo=img, caption=text)
    elif len(moves) == 1 and dice != 6:
        game.move(game.turn, moves[0])
        text = (
            f"🎲 **{player_name} rolled {dice}**\n"
            f"✅ Moved Token {moves[0]+1}\n\n"
        )
        if game.winner:
            winner = "Red" if game.winner == 0 else "Green"
            text += f"🏆 **{winner.upper()} WINS!** 🎉"
        elif dice != 6:
            game.turn = 1 - game.turn
            next_player = "Red" if game.turn == 0 else "Green"
            text += f"➡️ **{next_player}'s turn** - Type `/roll`"
        else:
            text += "🎲 Roll again! Type `/roll`"
        
        img = draw_board(game)
        await message.reply_photo(photo=img, caption=text)
    else:
        game.waiting_token = True
        text = (
            f"🎲 **{player_name} rolled {dice}**\n"
            f"✅ Valid tokens: {', '.join(str(m+1) for m in moves)}\n\n"
            f"➡️ **Type token number (1-4) to move!**"
        )
        img = draw_board(game)
        await message.reply_photo(photo=img, caption=text)

@app.on_message(filters.regex(r'^[1-4]$'))
async def token_input(client: Client, message: Message):
    """Handle token selection (1-4)"""
    chat_id = message.chat.id
    
    game = None
    for g in games.values():
        if g.chat_id == chat_id and g.winner is None:
            game = g
            break
    
    if not game or not game.waiting_token:
        return
    
    if message.from_user.id != game.players[game.turn]:
        return
    
    token_idx = int(message.text) - 1
    moves = game.valid_moves(game.turn)
    
    if token_idx not in moves:
        return await message.reply(f"❌ Invalid token! Valid: {', '.join(str(m+1) for m in moves)}")
    
    game.move(game.turn, token_idx)
    player_name = "Red" if game.turn == 0 else "Green"
    
    text = (
        f"✅ **Token {token_idx+1} moved!**\n\n"
    )
    
    if game.winner:
        winner = "Red" if game.winner == 0 else "Green"
        text += f"🏆 **{winner.upper()} WINS!** 🎉"
    elif game.dice != 6:
        game.turn = 1 - game.turn
        game.waiting_token = False
        next_player = "Red" if game.turn == 0 else "Green"
        text += f"➡️ **{next_player}'s turn** - Type `/roll`"
    else:
        game.waiting_token = False
        text += "🎲 Roll again! Type `/roll`"
    
    img = draw_board(game)
    await message.reply_photo(photo=img, caption=text)

@app.on_message(filters.command("start"))
async def cmd_help(client: Client, message: Message):
    """Help command"""
    text = (
        "🎮 **Ludo Bot - How to Play**\n\n"
        "**Inline Mode:**\n"
        f"Type `@{(await app.get_me()).username} game` to create a game\n\n"
        "**Commands:**\n"
        "`/roll` - Roll the dice\n"
        "`1-4` - Select token to move\n\n"
        "**Rules:**\n"
        "- Need 6 to move token out of base\n"
        "- Capture opponent by landing on them\n"
        "- Safe spots: Stars on board\n"
        "- First to get all tokens home wins!"
    )
    await message.reply(text, parse_mode=ParseMode.MARKDOWN)

if __name__ == "__main__":
    logger.info(" Ludo Bot Started - Inline Mode Enabled")
    app.run()
