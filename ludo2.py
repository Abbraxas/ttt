#!/usr/bin/env python3
"""
Axiom Ludo Bot - SIMPLE COMMAND BASED (No Inline Mode Issues)
Group chat mein /newludo se game start, /join se dost join kare
"""

import os
import random
import logging
import io
import asyncio
from typing import Dict, List, Optional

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

# Games stored by chat_id
games: Dict[int, dict] = {}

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
    def __init__(self, chat_id: int):
        self.chat_id = chat_id
        self.players = {}  # 0: user_id, 1: user_id
        self.player_names = {}  # 0: name, 1: name
        self.turn = 0
        self.dice = 0
        self.waiting_token = False
        self.winner = None
        self.tokens = {0: [-1]*4, 1: [-1]*4}
        self.message_id = None
    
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
    
    for i in range(16):
        d.line([(i*cell, 0), (i*cell, 600)], fill='#ddd')
        d.line([(0, i*cell), (600, i*cell)], fill='#ddd')
    
    # Red base - Dark red with thick border
    d.rectangle([0, 0, 6*cell, 6*cell], fill='#ff6b6b', outline='#c0392b', width=4)
    # Green base - Dark green with thick border  
    d.rectangle([9*cell, 9*cell, 15*cell, 15*cell], fill='#51cf66', outline='#2d8a4e', width=4)
    
    # Path cells with better borders
    for r, c in PATH:
        d.rectangle([c*cell+1, r*cell+1, (c+1)*cell-1, (r+1)*cell-1], fill='#f8f9fa', outline='#adb5bd', width=1)
    
    # Home stretches - vibrant colors
    for r, c in HOME_RED:
        d.rectangle([c*cell+1, r*cell+1, (c+1)*cell-1, (r+1)*cell-1], fill='#ff8787', outline='#fa5252')
    for r, c in HOME_GREEN:
        d.rectangle([c*cell+1, r*cell+1, (c+1)*cell-1, (r+1)*cell-1], fill='#69db7c', outline='#40c057')
    
    d.rectangle([6*cell, 6*cell, 9*cell, 9*cell], fill='#ffd43b', outline='#f59f00', width=4)
    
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
    
    turn = "RED TURN" if g.turn == 0 else "GREEN TURN"
    d.text((10, 10), turn, fill='#f00' if g.turn == 0 else '#0a0', font=FONT)
    if g.dice > 0:
        d.text((400, 10), f"DICE: {g.dice}", fill='#000', font=FONT)
    
    buf = io.BytesIO()
    img.save(buf, 'PNG')
    buf.seek(0)
    return buf

async def send_board(game: LudoGame, caption: str, msg_obj=None):
    img = draw_board(game)
    
    try:
        if msg_obj and hasattr(msg_obj, 'edit_message_media'):
            await msg_obj.edit_message_media(
                InputMediaPhoto(media=img, caption=caption)
            )
        else:
            msg = await app.send_photo(game.chat_id, photo=img, caption=caption)
            game.message_id = msg.id
    except Exception as e:
        logger.error(f"Send error: {e}")

@app.on_message(filters.command("newludo"))
async def new_ludo(client: Client, message: Message):
    """Create new Ludo game in group"""
    chat_id = message.chat.id
    
    if chat_id in games:
        return await message.reply("❌ Game already active! Wait for it to finish or use /resetludo")
    
    game = LudoGame(chat_id)
    game.players[0] = message.from_user.id
    game.player_names[0] = message.from_user.mention
    games[chat_id] = game
    
    text = (
        f"🎮 NEW LUDO GAME CREATED! \n\n"
        f"🔴  Red (Player 1):  {message.from_user.mention}\n"
        f"🟢  Green (Player 2):  Waiting for someone to join...\n\n"
        f"📝  How to join:  Type `/joinludo`\n"
        f"🎲  How to play:  Type `/roll` on your turn\n"
        f"🔢  Move token:  Type 1, 2, 3, or 4"
    )
    
    await message.reply(text, parse_mode=ParseMode.MARKDOWN)

@app.on_message(filters.command("joinludo"))
async def join_ludo(client: Client, message: Message):
    """Join existing game"""
    chat_id = message.chat.id
    
    if chat_id not in games:
        return await message.reply("❌ No active game! Use /newludo first")
    
    game = games[chat_id]
    
    if game.players.get(1):
        return await message.reply("⛔ Game already full! Red player starts.")
    
    if message.from_user.id == game.players[0]:
        return await message.reply("⛔ You already created the game! Wait for someone else to join.")
    
    game.players[1] = message.from_user.id
    game.player_names[1] = message.from_user.mention
    
    text = (
        f"✅  {message.from_user.mention} joined as GREEN! \n\n"
        f" Red: {game.player_names[0]}\n"
        f"🟢 Green: {game.player_names[1]}\n\n"
        f"🎲  Red's turn!  Type /roll to begin."
    )
    
    await message.reply(text, parse_mode=ParseMode.MARKDOWN)
    
    # Send initial board
    img = draw_board(game)
    await app.send_photo(chat_id, photo=img, caption=" Game Board - Red starts!")

@app.on_message(filters.command("roll"))
async def roll_dice(client: Client, message: Message):
    """Roll dice"""
    chat_id = message.chat.id
    
    if chat_id not in games:
        return await message.reply("❌ No active game! Use /newludo")
    
    game = games[chat_id]
    
    if not game.players.get(1):
        return await message.reply("⏳ Waiting for second player to join with /joinludo")
    
    if message.from_user.id != game.players[game.turn]:
        current_player = game.player_names[game.turn]
        return await message.reply(f"⛔ Not your turn! {current_player}'s turn.")
    
    if game.waiting_token:
        return await message.reply(" Select a token first! Type 1, 2, 3, or 4")
    
    dice = game.roll()
    moves = game.valid_moves(game.turn)
    
    player_name = game.player_names[game.turn]
    player_color = "🔴 Red" if game.turn == 0 else "🟢 Green"
    
    if not moves:
        text = f"🎲  {player_color} {player_name} rolled {dice} \n❌ No valid moves! "
        if dice != 6:
            text += "Turn skipped.\n\n"
            game.turn = 1 - game.turn
            next_player = game.player_names[game.turn]
            next_color = "🔴 Red" if game.turn == 0 else "🟢 Green"
            text += f"➡️  {next_color} {next_player}'s turn  - Type `/roll`"
        else:
            text += "Roll again!\n\n➡️ Type `/roll` again"
        
        await send_board(game, text)
    elif len(moves) == 1 and dice != 6:
        game.move(game.turn, moves[0])
        text = f"  {player_color} {player_name} rolled {dice} \n✅ Moved Token {moves[0]+1}\n\n"
        
        if game.winner:
            winner_name = game.player_names[game.winner]
            winner_color = "🔴 Red" if game.winner == 0 else "🟢 Green"
            text += f"🏆  {winner_color} {winner_name} WINS!  🎉"
            del games[chat_id]
        elif dice != 6:
            game.turn = 1 - game.turn
            next_player = game.player_names[game.turn]
            next_color = "🔴 Red" if game.turn == 0 else "🟢 Green"
            text += f"➡️  {next_color} {next_player}'s turn  - Type `/roll`"
        else:
            text += "🎲 Roll again! Type `/roll`"
        
        await send_board(game, text)
    else:
        game.waiting_token = True
        valid_tokens = ", ".join(str(m+1) for m in moves)
        text = (
            f"🎲  {player_color} {player_name} rolled {dice} \n"
            f"✅ Valid tokens: {valid_tokens}\n\n"
            f"➡️  Type token number (1-4) to move! "
        )
        await send_board(game, text)

@app.on_message(filters.regex(r'^[1-4]$') & filters.text)
async def token_input(client: Client, message: Message):
    """Handle token selection"""
    chat_id = message.chat.id
    
    if chat_id not in games:
        return
    
    game = games[chat_id]
    
    if not game.waiting_token:
        return
    
    if message.from_user.id != game.players[game.turn]:
        return
    
    token_idx = int(message.text) - 1
    moves = game.valid_moves(game.turn)
    
    if token_idx not in moves:
        valid = ", ".join(str(m+1) for m in moves)
        return await message.reply(f"❌ Invalid token! Valid: {valid}")
    
    game.move(game.turn, token_idx)
    player_name = game.player_names[game.turn]
    player_color = "🔴 Red" if game.turn == 0 else " Green"
    
    text = f"✅  {player_color} {player_name} moved Token {token_idx+1}! \n\n"
    
    if game.winner:
        winner_name = game.player_names[game.winner]
        winner_color = "🔴 Red" if game.winner == 0 else "🟢 Green"
        text += f"🏆  {winner_color} {winner_name} WINS!  🎉"
        del games[chat_id]
    elif game.dice != 6:
        game.turn = 1 - game.turn
        game.waiting_token = False
        next_player = game.player_names[game.turn]
        next_color = "🔴 Red" if game.turn == 0 else "🟢 Green"
        text += f"➡️  {next_color} {next_player}'s turn  - Type `/roll`"
    else:
        game.waiting_token = False
        text += "🎲 Roll again! Type `/roll`"
    
    await send_board(game, text)

@app.on_message(filters.command("resetludo"))
async def reset_ludo(client: Client, message: Message):
    """Reset current game"""
    chat_id = message.chat.id
    if chat_id in games:
        del games[chat_id]
        await message.reply("✅ Game reset! Use /newludo to start fresh.")
    else:
        await message.reply("❌ No active game to reset.")

@app.on_message(filters.command("ludostats"))
async def ludo_stats(client: Client, message: Message):
    """Show current game status"""
    chat_id = message.chat.id
    if chat_id not in games:
        return await message.reply("❌ No active game!")
    
    game = games[chat_id]
    red_name = game.player_names.get(0, "Unknown")
    green_name = game.player_names.get(1, "Waiting...")
    current = game.player_names[game.turn]
    
    text = (
        f"🎮  Game Status \n\n"
        f"🔴 Red: {red_name}\n"
        f"🟢 Green: {green_name}\n\n"
        f"🎲  Current turn:  {current}\n"
        f"🎯  Dice:  {game.dice if game.dice > 0 else 'Not rolled yet'}"
    )
    
    await message.reply(text, parse_mode=ParseMode.MARKDOWN)

@app.on_message(filters.command("start"))
async def cmd_help(client: Client, message: Message):
    """Help command"""
    text = (
        "  Ludo Bot - How to Play \n\n"
        " Commands: \n"
        "`/newludo` - Create new game (you become Red)\n"
        "`/joinludo` - Join as Green\n"
        "`/roll` - Roll dice on your turn\n"
        "`1-4` - Select token to move\n"
        "`/ludostats` - Check game status\n"
        "`/resetludo` - Reset current game\n\n"
        " Rules: \n"
        "- Need 6 to move token out of base\n"
        "- Capture opponent by landing on them\n"
        "- Safe spots: Stars on board\n"
        "- First to get all tokens home wins!"
    )
    await message.reply(text, parse_mode=ParseMode.MARKDOWN)

if __name__ == "__main__":
    logger.info("🎮 Ludo Bot Started - Command Based Mode")
    app.run()
