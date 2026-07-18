#!/usr/bin/env python3
"""
Axiom Ludo Bot V2 - SINGLE MESSAGE EDIT MODE
Like Word Guess - One message, inline buttons, no spam
"""

import os
import random
import logging
import io
from typing import Dict, List

from pyrogram import Client, filters
from pyrogram.types import Message, InlineKeyboardButton, InlineKeyboardMarkup, CallbackQuery, InputMediaPhoto
from pyrogram.enums import ParseMode
from PIL import Image, ImageDraw, ImageFont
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

try:
    FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 24)
except:
    FONT = ImageFont.load_default()

games: Dict[int, dict] = {}

# LUDO PATH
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
    def __init__(self, chat_id: int, msg_id: int):
        self.chat_id = chat_id
        self.message_id = msg_id
        self.players = {}
        self.player_names = {}
        self.turn = 0
        self.dice = 0
        self.winner = None
        self.tokens = {0: [-1]*4, 1: [-1]*4}
    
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
    img = Image.new('RGB', (600, 600), '#1a1a2e')
    d = ImageDraw.Draw(img)
    cell = 600 // 15
    
    # Dark grid
    for i in range(16):
        d.line([(i*cell, 0), (i*cell, 600)], fill='#333', width=1)
        d.line([(0, i*cell), (600, i*cell)], fill='#333', width=1)
    
    # Bases - Dark vibrant colors
    d.rectangle([0, 0, 6*cell, 6*cell], fill='#c0392b', outline='#e74c3c', width=4)
    d.rectangle([9*cell, 9*cell, 15*cell, 15*cell], fill='#27ae60', outline='#2ecc71', width=4)
    
    # Paths
    for r, c in PATH:
        d.rectangle([c*cell+1, r*cell+1, (c+1)*cell-1, (r+1)*cell-1], fill='#2c3e50', outline='#34495e')
    
    # Home stretches
    for r, c in HOME_RED:
        d.rectangle([c*cell+1, r*cell+1, (c+1)*cell-1, (r+1)*cell-1], fill='#e74c3c')
    for r, c in HOME_GREEN:
        d.rectangle([c*cell+1, r*cell+1, (c+1)*cell-1, (r+1)*cell-1], fill='#2ecc71')
    
    # Center
    d.rectangle([6*cell, 6*cell, 9*cell, 9*cell], fill='#f1c40f', outline='#f39c12', width=4)
    
    # Tokens
    for p in [0, 1]:
        color = '#e74c3c' if p == 0 else '#2ecc71'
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
            d.ellipse([cx-20, cy-20, cx+20, cy+20], fill=color, outline='#fff', width=3)
            d.text((cx-6, cy-10), str(i+1), fill='#fff', font=FONT)
    
    # Turn indicator
    turn = "RED TURN" if g.turn == 0 else "GREEN TURN"
    d.text((10, 10), turn, fill='#e74c3c' if g.turn == 0 else '#2ecc71', font=FONT)
    if g.dice > 0:
        d.text((400, 10), f"DICE: {g.dice}", fill='#fff', font=FONT)
    
    buf = io.BytesIO()
    img.save(buf, 'PNG')
    buf.seek(0)
    return buf

def create_keyboard(game: LudoGame) -> InlineKeyboardMarkup:
    """Create inline keyboard based on game state"""
    buttons = []
    
    if game.winner:
        buttons.append([InlineKeyboardButton(" New Game", callback_data="new_game")])
    else:
        current_player = game.players.get(game.turn)
        if current_player:
            buttons.append([InlineKeyboardButton("🎲 Roll Dice", callback_data="roll_dice")])
        
        if game.dice > 0:
            moves = game.valid_moves(game.turn)
            if moves:
                token_row = [InlineKeyboardButton(f"Token {m+1}", callback_data=f"token_{m}") for m in moves]
                buttons.append(token_row)
    
    return InlineKeyboardMarkup(buttons)

def get_caption(game: LudoGame) -> str:
    """Get game caption"""
    if game.winner:
        winner_name = game.player_names.get(game.winner, "Unknown")
        return f"🏆 {winner_name} WINS! "
    
    player_name = game.player_names.get(game.turn, "Unknown")
    turn_text = "🔴 RED" if game.turn == 0 else "🟢 GREEN"
    
    caption = f"{turn_text}'s TURN - {player_name}\n"
    if game.dice > 0:
        caption += f"🎲 Dice: {game.dice}"
    
    return caption

async def update_game_message(game: LudoGame):
    """Update the game message with new board and buttons"""
    try:
        img = draw_board(game)
        caption = get_caption(game)
        keyboard = create_keyboard(game)
        
        await app.edit_message_media(
            chat_id=game.chat_id,
            message_id=game.message_id,
            media=InputMediaPhoto(media=img, caption=caption),
            reply_markup=keyboard
        )
    except Exception as e:
        logger.error(f"Update error: {e}")

@app.on_message(filters.command("newludo"))
async def new_ludo(client: Client, message: Message):
    """Create new game with editable message"""
    chat_id = message.chat.id
    
    if chat_id in games:
        return await message.reply("❌ Game already active!")
    
    # Send initial message that will be edited
    img = draw_board(LudoGame(chat_id, 0))
    msg = await app.send_photo(
        chat_id, 
        photo=img, 
        caption="🎮 NEW LUDO GAME CREATED!\n\n🔴 Red: Waiting...\n🟢 Green: Waiting...\n\nClick 'Join Game' to start!",
        reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🟢 Join as Green", callback_data="join_game")]])
    )
    
    game = LudoGame(chat_id, msg.id)
    game.players[0] = message.from_user.id
    game.player_names[0] = message.from_user.first_name
    games[chat_id] = game

@app.on_callback_query(filters.regex("^join_game$"))
async def join_game(client: Client, query: CallbackQuery):
    """Join existing game"""
    chat_id = query.message.chat.id
    
    if chat_id not in games:
        return await query.answer("Game not found!", show_alert=True)
    
    game = games[chat_id]
    
    if game.players.get(1):
        return await query.answer("Game already full!", show_alert=True)
    
    game.players[1] = query.from_user.id
    game.player_names[1] = query.from_user.first_name
    
    await query.answer("✅ Joined as Green! Red starts.")
    await update_game_message(game)

@app.on_callback_query(filters.regex("^roll_dice$"))
async def roll_dice(client: Client, query: CallbackQuery):
    """Roll dice via button"""
    chat_id = query.message.chat.id
    
    if chat_id not in games:
        return await query.answer("Game not found!", show_alert=True)
    
    game = games[chat_id]
    
    if query.from_user.id != game.players[game.turn]:
        return await query.answer("Not your turn!", show_alert=True)
    
    dice = game.roll()
    moves = game.valid_moves(game.turn)
    
    if not moves:
        if dice != 6:
            game.turn = 1 - game.turn
        await update_game_message(game)
    elif len(moves) == 1 and dice != 6:
        game.move(game.turn, moves[0])
        if dice != 6:
            game.turn = 1 - game.turn
        await update_game_message(game)
    else:
        await update_game_message(game)
    
    await query.answer()

@app.on_callback_query(filters.regex("^token_(\d+)$"))
async def move_token(client: Client, query: CallbackQuery):
    """Move selected token"""
    chat_id = query.message.chat.id
    
    if chat_id not in games:
        return
    
    game = games[chat_id]
    token_idx = int(query.data.split("_")[1])
    
    if query.from_user.id != game.players[game.turn]:
        return await query.answer("Not your turn!", show_alert=True)
    
    game.move(game.turn, token_idx)
    
    if not game.winner and game.dice != 6:
        game.turn = 1 - game.turn
    
    await update_game_message(game)
    await query.answer()

@app.on_callback_query(filters.regex("^new_game$"))
async def new_game(client: Client, query: CallbackQuery):
    """Start new game"""
    chat_id = query.message.chat.id
    if chat_id in games:
        del games[chat_id]
    await query.answer("Use /newludo to start fresh game", show_alert=True)

@app.on_message(filters.command("start"))
async def cmd_help(client: Client, message: Message):
    text = (
        "🎮 Ludo Bot\n\n"
        "/newludo - Create game\n"
        "Join with button\n"
        "Roll dice with button\n"
        "Select token with buttons\n\n"
        "One message, no spam!"
    )
    await message.reply(text)

if __name__ == "__main__":
    logger.info("🎮 Ludo Bot Started - Single Message Mode")
    app.run()
