#!/usr/bin/env python3
"""
Axiom Ludo Bot - DUAL MESSAGE SYSTEM
Dice result in chat + Button → Edit Board Message
Like Word Guess Bot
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
    def __init__(self, chat_id: int, board_msg_id: int):
        self.chat_id = chat_id
        self.board_msg_id = board_msg_id
        self.players = {}
        self.player_names = {}
        self.turn = 0
        self.dice = 0
        self.winner = None
        self.tokens = {0: [-1]*4, 1: [-1]*4}
        self.waiting_token = False
    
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
    
    for i in range(16):
        d.line([(i*cell, 0), (i*cell, 600)], fill='#333', width=1)
        d.line([(0, i*cell), (600, i*cell)], fill='#333', width=1)
    
    d.rectangle([0, 0, 6*cell, 6*cell], fill='#c0392b', outline='#e74c3c', width=4)
    d.rectangle([9*cell, 9*cell, 15*cell, 15*cell], fill='#27ae60', outline='#2ecc71', width=4)
    
    for r, c in PATH:
        d.rectangle([c*cell+1, r*cell+1, (c+1)*cell-1, (r+1)*cell-1], fill='#2c3e50', outline='#34495e')
    
    for r, c in HOME_RED:
        d.rectangle([c*cell+1, r*cell+1, (c+1)*cell-1, (r+1)*cell-1], fill='#e74c3c')
    for r, c in HOME_GREEN:
        d.rectangle([c*cell+1, r*cell+1, (c+1)*cell-1, (r+1)*cell-1], fill='#2ecc71')
    
    d.rectangle([6*cell, 6*cell, 9*cell, 9*cell], fill='#f1c40f', outline='#f39c12', width=4)
    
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
    
    turn = "RED TURN" if g.turn == 0 else "GREEN TURN"
    d.text((10, 10), turn, fill='#e74c3c' if g.turn == 0 else '#2ecc71', font=FONT)
    if g.dice > 0:
        d.text((400, 10), f"DICE: {g.dice}", fill='#fff', font=FONT)
    
    buf = io.BytesIO()
    img.save(buf, 'PNG')
    buf.seek(0)
    return buf

async def update_board_message(game: LudoGame):
    """Update the board message (always same message)"""
    try:
        img = draw_board(game)
        
        # Caption
        if game.winner:
            winner_name = game.player_names.get(game.winner, "Unknown")
            caption = f"🏆 {winner_name} WINS!"
        else:
            player_name = game.player_names.get(game.turn, "Unknown")
            turn_text = "🔴 RED" if game.turn == 0 else " GREEN"
            caption = f"{turn_text}'s TURN - {player_name}\nDice: {game.dice if game.dice > 0 else 'Roll now'}"
        
        # Keyboard - Token selection buttons if waiting
        keyboard = None
        if game.waiting_token and not game.winner:
            moves = game.valid_moves(game.turn)
            if moves:
                btns = [[InlineKeyboardButton(f"Token {m+1}", callback_data=f"token_{m}")] for m in moves]
                keyboard = InlineKeyboardMarkup(btns)
        
        await app.edit_message_media(
            chat_id=game.chat_id,
            message_id=game.board_msg_id,
            media=InputMediaPhoto(media=img, caption=caption),
            reply_markup=keyboard
        )
    except Exception as e:
        logger.error(f"Board update error: {e}")

@app.on_message(filters.command("newludo"))
async def new_ludo(client: Client, message: Message):
    """Create new game"""
    chat_id = message.chat.id
    
    if chat_id in games:
        return await message.reply("❌ Game already active!")
    
    # Create and send board message (this will be edited)
    game = LudoGame(chat_id, 0)
    game.players[0] = message.from_user.id
    game.player_names[0] = message.from_user.first_name
    
    img = draw_board(game)
    board_msg = await app.send_photo(
        chat_id,
        photo=img,
        caption="🎮 NEW LUDO GAME!\n🔴 Red: " + message.from_user.first_name + "\n Green: Waiting...\n\nUse /joinludo to join",
    )
    
    game.board_msg_id = board_msg.id
    games[chat_id] = game
    
    await message.reply("✅ Game created! Share /joinludo with your friend.")

@app.on_message(filters.command("joinludo"))
async def join_ludo(client: Client, message: Message):
    """Join game"""
    chat_id = message.chat.id
    
    if chat_id not in games:
        return await message.reply("❌ No active game!")
    
    game = games[chat_id]
    
    if game.players.get(1):
        return await message.reply("⛔ Game already full!")
    
    if message.from_user.id == game.players[0]:
        return await message.reply("⛔ You created the game!")
    
    game.players[1] = message.from_user.id
    game.player_names[1] = message.from_user.first_name
    
    await message.reply(f"✅ {message.from_user.first_name} joined as GREEN!\n\n🎲 Red's turn - Type /roll")
    await update_board_message(game)

@app.on_message(filters.command("roll"))
async def roll_dice(client: Client, message: Message):
    """Roll dice - Shows result in chat with button to view board"""
    chat_id = message.chat.id
    
    if chat_id not in games:
        return await message.reply(" No active game!")
    
    game = games[chat_id]
    
    if not game.players.get(1):
        return await message.reply(" Waiting for second player!")
    
    if message.from_user.id != game.players[game.turn]:
        current = game.player_names[game.turn]
        return await message.reply(f"⛔ Not your turn! {current}'s turn.")
    
    if game.waiting_token:
        return await message.reply("⏳ Select a token first!")
    
    # Roll dice
    dice = game.roll()
    moves = game.valid_moves(game.turn)
    
    player_name = game.player_names[game.turn]
    player_color = "🔴 Red" if game.turn == 0 else "🟢 Green"
    
    # Send dice result in chat WITH BUTTON to view board
    if not moves:
        text = f"🎲 {player_color} {player_name} rolled {dice}\n❌ No valid moves! "
        if dice != 6:
            text += "Turn skipped."
            game.turn = 1 - game.turn
            next_player = game.player_names[game.turn]
            next_color = "🔴 Red" if game.turn == 0 else "🟢 Green"
            text += f"\n➡️ {next_color} {next_player}'s turn - Type /roll"
        else:
            text += " Roll again!"
        
        # Button to view board
        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🎮 View Board", callback_data="view_board")]])
        await app.send_message(chat_id, text, reply_markup=keyboard)
    elif len(moves) == 1 and dice != 6:
        game.move(game.turn, moves[0])
        text = f" {player_color} {player_name} rolled {dice}\n✅ Auto-moved Token {moves[0]+1}"
        
        if game.winner:
            winner = game.player_names[game.winner]
            text += f"\n {winner} WINS!"
            del games[chat_id]
        elif dice != 6:
            game.turn = 1 - game.turn
            next_player = game.player_names[game.turn]
            next_color = "🔴 Red" if game.turn == 0 else " Green"
            text += f"\n️ {next_color} {next_player}'s turn - Type /roll"
        else:
            text += " Roll again!"
        
        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🎮 View Board", callback_data="view_board")]])
        await app.send_message(chat_id, text, reply_markup=keyboard)
        await update_board_message(game)
    else:
        # Multiple moves - set waiting state
        game.waiting_token = True
        valid_tokens = ", ".join(str(m+1) for m in moves)
        text = f"🎲 {player_color} {player_name} rolled {dice}\n✅ Valid tokens: {valid_tokens}\n\n👇 Tap button below to select token!"
        
        # Button to view board with token options
        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🎮 Select Token (View Board)", callback_data="view_board")]])
        await app.send_message(chat_id, text, reply_markup=keyboard)

@app.on_callback_query(filters.regex("^view_board$"))
async def view_board(client: Client, query: CallbackQuery):
    """Show board with token selection buttons"""
    chat_id = query.message.chat.id
    
    if chat_id not in games:
        return await query.answer("Game not found!", show_alert=True)
    
    game = games[chat_id]
    
    # Update board message with token buttons
    await update_board_message(game)
    await query.answer("Board updated! Select a token from the board message.")

@app.on_callback_query(filters.regex("^token_(\d+)$"))
async def move_token(client: Client, query: CallbackQuery):
    """Move selected token from board message"""
    chat_id = query.message.chat.id
    
    if chat_id not in games:
        return
    
    game = games[chat_id]
    token_idx = int(query.data.split("_")[1])
    
    if query.from_user.id != game.players[game.turn]:
        return await query.answer("Not your turn!", show_alert=True)
    
    if not game.waiting_token:
        return await query.answer("Wait for dice roll!", show_alert=True)
    
    game.move(game.turn, token_idx)
    game.waiting_token = False
    
    player_name = game.player_names[game.turn]
    text = f"✅ {player_name} moved Token {token_idx+1}!"
    
    if game.winner:
        winner = game.player_names[game.winner]
        text = f"🏆 {winner} WINS!"
        del games[chat_id]
    elif game.dice != 6:
        game.turn = 1 - game.turn
        next_player = game.player_names[game.turn]
        next_color = "🔴 Red" if game.turn == 0 else "🟢 Green"
        text += f"\n️ {next_color} {next_player}'s turn - Type /roll"
    else:
        text += " Roll again! Type /roll"
    
    # Send result in chat
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton(" View Board", callback_data="view_board")]])
    await app.send_message(chat_id, text, reply_markup=keyboard)
    await update_board_message(game)
    await query.answer()

@app.on_message(filters.command("start"))
async def cmd_help(client: Client, message: Message):
    text = (
        "🎮 Ludo Bot - How to Play\n\n"
        "/newludo - Create game\n"
        "/joinludo - Join as Green\n"
        "/roll - Roll dice (on your turn)\n\n"
        "**How it works:**\n"
        "1. Roll dice in chat\n"
        "2. Click 'View Board' button\n"
        "3. Select token from board\n"
        "4. Board updates automatically!"
    )
    await message.reply(text, parse_mode=ParseMode.MARKDOWN)

if __name__ == "__main__":
    logger.info("🎮 Ludo Bot Started - Dual Message Mode")
    app.run()
