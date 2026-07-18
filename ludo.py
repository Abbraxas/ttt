#!/usr/bin/env python3
"""
Axiom Ludo Bot V5 - PROPER LUDO LOGIC
Correct paths, proper movement, real game feel
"""

import os
import random
import logging
import io
import asyncio
from typing import Dict, List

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
except:
    exit(1)

app = Client("ludo_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)

# Load fonts
try:
    FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
except:
    FONT = ImageFont.load_default()

games: Dict[int, dict] = {}

# PROPER LUDO PATH (52 steps clockwise)
# Starting from Red's start position (6,1) going clockwise
PATH_COORDS = [
    # Red path: Bottom to top (0-12)
    (6,1),(6,2),(6,3),(6,4),(6,5),
    (5,6),(4,6),(3,6),(2,6),(1,6),(0,6),
    (0,7),(0,8),
    # Top to right (13-25)  
    (1,8),(2,8),(3,8),(4,8),(5,8),
    (6,9),(6,10),(6,11),(6,12),(6,13),(6,14),
    (7,14),(8,14),
    # Right to bottom (26-38) - Green's start at 26
    (8,13),(8,12),(8,11),(8,10),(8,9),
    (9,8),(10,8),(11,8),(12,8),(13,8),(14,8),
    (14,7),(14,6),
    # Bottom to left (39-51)
    (13,6),(12,6),(11,6),(10,6),(9,6),
    (8,5),(8,4),(8,3),(8,2),(8,1),(8,0),
    (7,0),(6,0)
]

# Home stretches (final 6 steps to center)
HOME_RED = [(7,1),(7,2),(7,3),(7,4),(7,5),(7,6)]  # Index 52-57
HOME_GREEN = [(7,13),(7,12),(7,11),(7,10),(7,9),(7,8)]  # Index 52-57

# Base positions
BASE_RED = [(1,1),(1,4),(4,1),(4,4)]
BASE_GREEN = [(10,10),(10,13),(13,10),(13,13)]

# Safe spots (stars) - tokens can't be captured here
SAFE_SPOTS = {0, 8, 13, 21, 26, 34, 39, 47}

class LudoGame:
    def __init__(self, chat_id: int, mode: str = "cpu"):
        self.chat_id = chat_id
        self.mode = mode  # "cpu" or "2player"
        self.turn = 0  # 0 = Red (Player 1), 1 = Green (Player 2/CPU)
        self.dice = 0
        self.waiting_move = False
        self.winner = None
        self.message_id = None
        
        # Token positions: -1 = Base, 0-51 = Main track, 52-57 = Home stretch, 58 = Finished
        # Red starts at path index 0, Green starts at path index 26
        self.tokens = {
            0: [-1, -1, -1, -1],  # Red tokens
            1: [-1, -1, -1, -1]   # Green tokens
        }
    
    def roll_dice(self) -> int:
        self.dice = random.randint(1, 6)
        return self.dice
    
    def get_valid_moves(self, player: int) -> List[int]:
        """Get list of token indices that can move"""
        valid = []
        dice = self.dice
        
        for i in range(4):
            pos = self.tokens[player][i]
            
            if pos == 58:  # Already finished
                continue
            
            if pos == -1:  # In base - need 6 to come out
                if dice == 6:
                    valid.append(i)
            else:
                # Calculate absolute position on track
                start_pos = 0 if player == 0 else 26
                
                if pos < 52:  # On main track
                    # Calculate progress from start
                    progress = (pos - start_pos) % 52
                else:  # In home stretch (52-57)
                    progress = 52 + (pos - 52)
                
                new_progress = progress + dice
                
                # Can't overshoot home (position 57)
                if new_progress <= 57:
                    valid.append(i)
        
        return valid
    
    def move_token(self, player: int, token_idx: int):
        """Move token and handle captures"""
        pos = self.tokens[player][token_idx]
        dice = self.dice
        
        if pos == -1:
            # Move out of base to start position
            self.tokens[player][token_idx] = 0 if player == 0 else 26
        else:
            # Move forward
            new_pos = pos + dice
            
            # Check if entering home stretch
            if player == 0:  # Red
                if new_pos > 51 and new_pos <= 57:
                    self.tokens[player][token_idx] = new_pos
                elif new_pos <= 51:
                    self.tokens[player][token_idx] = new_pos
                    # Check capture
                    self._check_capture(player, new_pos)
            else:  # Green
                if pos < 52:
                    if new_pos > 51:
                        # Enter home stretch
                        self.tokens[player][token_idx] = 52 + (new_pos - 52)
                    else:
                        self.tokens[player][token_idx] = new_pos
                        self._check_capture(player, new_pos)
                else:
                    # Already in home stretch
                    if new_pos <= 57:
                        self.tokens[player][token_idx] = new_pos
        
        # Check if all tokens finished
        if all(t == 58 for t in self.tokens[player]):
            self.winner = player
    
    def _check_capture(self, player: int, pos: int):
        """Capture opponent token if on same non-safe spot"""
        if pos in SAFE_SPOTS or pos >= 52:
            return
        
        opponent = 1 - player
        for i in range(4):
            if self.tokens[opponent][i] == pos:
                # Capture! Send back to base
                self.tokens[opponent][i] = -1
                logger.info(f"Player {player} captured Player {opponent} token!")

def draw_ludo_board(game: LudoGame) -> io.BytesIO:
    """Draw professional Ludo board"""
    size = 600
    cell = size // 15
    img = Image.new('RGB', (size, size), '#f0f0f0')
    draw = ImageDraw.Draw(img)
    
    # Draw grid
    for i in range(16):
        draw.line([(i*cell, 0), (i*cell, size)], fill='#ccc', width=1)
        draw.line([(0, i*cell), (size, i*cell)], fill='#ccc', width=1)
    
    # Color bases with gradient
    draw.rectangle([0, 0, 6*cell, 6*cell], fill='#ffb3b3', outline='#ff0000', width=3)
    draw.rectangle([9*cell, 9*cell, 15*cell, 15*cell], fill='#b3ffb3', outline='#00aa00', width=3)
    
    # Color paths
    for idx, (r, c) in enumerate(PATH_COORDS):
        if idx in SAFE_SPOTS:
            draw.rectangle([c*cell+2, r*cell+2, (c+1)*cell-2, (r+1)*cell-2], 
                          fill='#ffff99', outline='#ffcc00', width=2)
        else:
            draw.rectangle([c*cell+2, r*cell+2, (c+1)*cell-2, (r+1)*cell-2], 
                          fill='#fff', outline='#ddd')
    
    # Color home stretches
    for r, c in HOME_RED:
        draw.rectangle([c*cell+2, r*cell+2, (c+1)*cell-2, (r+1)*cell-2], fill='#ff9999')
    for r, c in HOME_GREEN:
        draw.rectangle([c*cell+2, r*cell+2, (c+1)*cell-2, (r+1)*cell-2], fill='#99ff99')
    
    # Center triangle
    draw.polygon([(6*cell, 6*cell), (9*cell, 6*cell), (7.5*cell, 7.5*cell)], fill='#ffcccc')
    draw.polygon([(6*cell, 9*cell), (9*cell, 9*cell), (7.5*cell, 7.5*cell)], fill='#ccffcc')
    draw.polygon([(6*cell, 6*cell), (6*cell, 9*cell), (7.5*cell, 7.5*cell)], fill='#ffffcc')
    draw.polygon([(9*cell, 6*cell), (9*cell, 9*cell), (7.5*cell, 7.5*cell)], fill='#ccffcc')
    
    # Draw tokens
    colors = ['#ff0000', '#00aa00']
    for player in [0, 1]:
        for i, pos in enumerate(game.tokens[player]):
            if pos == 58:
                continue  # Finished tokens not shown
            
            if pos == -1:
                # In base
                x, y = BASE_RED[i] if player == 0 else BASE_GREEN[i]
            elif pos >= 52:
                # In home stretch
                idx = pos - 52
                x, y = HOME_RED[idx] if player == 0 else HOME_GREEN[idx]
            else:
                # On main track
                y, x = PATH_COORDS[pos]
            
            cx = x * cell + cell // 2
            cy = y * cell + cell // 2
            
            # Draw token with 3D effect
            draw.ellipse([cx-18, cy-18, cx+18, cy+18], fill=colors[player], outline='#000', width=2)
            draw.ellipse([cx-12, cy-18, cx+12, cy-8], fill='#fff')  # Highlight
            draw.text((cx-5, cy-8), str(i+1), fill='#fff', font=FONT)
    
    # Turn indicator
    turn_text = "RED TURN (YOU)" if game.turn == 0 else "GREEN TURN (CPU)" if game.mode == "cpu" else "GREEN TURN (P2)"
    turn_color = '#ff0000' if game.turn == 0 else '#00aa00'
    draw.text((10, 10), turn_text, fill=turn_color, font=FONT)
    
    if game.dice > 0:
        draw.text((10, 35), f"DICE: {game.dice}", fill='#000', font=FONT)
    
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    buf.seek(0)
    return buf

async def send_game_update(obj, game: LudoGame, caption: str, is_new=False):
    """Send or update game message"""
    img_buf = draw_ludo_board(game)
    
    buttons = []
    if game.winner is not None:
        winner = "YOU WIN!" if game.winner == 0 else "CPU WINS!" if game.mode == "cpu" else "GREEN WINS!"
        buttons.append([InlineKeyboardButton("🔄 New Game", callback_data="new_game")])
        caption = f"🏆 {winner}\n{caption}"
    elif game.waiting_move:
        valid = game.get_valid_moves(game.turn)
        for t in valid:
            style = ButtonStyle.SUCCESS if game.turn == 0 else ButtonStyle.DANGER
            buttons.append([InlineKeyboardButton(f"Token {t+1}", callback_data=f"move_{t}", style=style)])
    else:
        style = ButtonStyle.SUCCESS if game.turn == 0 else ButtonStyle.DANGER
        buttons.append([InlineKeyboardButton(" Roll Dice", callback_data="roll_dice", style=style)])
    
    kb = InlineKeyboardMarkup(buttons) if buttons else None
    
    try:
        if is_new or not hasattr(obj, 'edit_message_media'):
            msg = await obj.reply_photo(photo=img_buf, caption=caption, reply_markup=kb, parse_mode=ParseMode.MARKDOWN)
            game.message_id = msg.id
        else:
            await obj.edit_message_media(
                InputMediaPhoto(media=img_buf, caption=caption, parse_mode=ParseMode.MARKDOWN),
                reply_markup=kb
            )
    except Exception as e:
        logger.error(f"Send error: {e}")

@app.on_message(filters.command(["start", "ludo"]))
async def start_game(client: Client, message: Message):
    """Start new Ludo game"""
    chat_id = message.chat.id
    game = LudoGame(chat_id, "cpu")
    games[chat_id] = game
    await send_game_update(message, game, "🎮 Ludo Started! You are RED.\nRoll dice to begin (need 6 to start).", is_new=True)

@app.on_callback_query(filters.regex("^roll_dice$"))
async def roll_dice_handler(client: Client, query: CallbackQuery):
    """Handle dice roll"""
    chat_id = query.message.chat.id
    if chat_id not in games:
        return await query.answer("No active game!", show_alert=True)
    
    game = games[chat_id]
    
    if game.turn != 0 or game.waiting_move:
        return await query.answer("Not your turn!", show_alert=True)
    
    dice = game.roll_dice()
    valid = game.get_valid_moves(0)
    
    if not valid:
        msg = f"🎲 Rolled {dice}. No valid moves! "
        if dice != 6:
            msg += "Turn skipped."
            game.turn = 1
            game.waiting_move = False
            await send_game_update(query.message, game, msg)
            if game.mode == "cpu":
                await handle_cpu_turn(query.message, game)
        else:
            msg += "Roll again!"
            await send_game_update(query.message, game, msg)
    elif len(valid) == 1 and dice != 6:
        # Auto-move if only one option
        game.move_token(0, valid[0])
        msg = f"🎲 {dice}. Moved Token {valid[0]+1}."
        if game.winner is None:
            game.turn = 1
        await send_game_update(query.message, game, msg)
        if game.turn == 1 and game.mode == "cpu":
            await handle_cpu_turn(query.message, game)
    else:
        game.waiting_move = True
        await send_game_update(query.message, game, f"🎲 Rolled {dice}. Select a token to move!")
    
    await query.answer()

@app.on_callback_query(filters.regex("^move_(\\d+)$"))
async def move_token_handler(client: Client, query: CallbackQuery):
    """Handle token movement"""
    chat_id = query.message.chat.id
    if chat_id not in games:
        return
    
    game = games[chat_id]
    token_idx = int(query.data.split("_")[1])
    
    if not game.waiting_move or game.turn != 0:
        return await query.answer("Wait for your turn!", show_alert=True)
    
    game.move_token(0, token_idx)
    msg = f"✅ Moved Token {token_idx+1}."
    
    if game.winner is None and game.dice != 6:
        game.turn = 1
    
    game.waiting_move = False
    await send_game_update(query.message, game, msg)
    
    if game.turn == 1 and game.mode == "cpu" and game.winner is None:
        await handle_cpu_turn(query.message, game)
    
    await query.answer()

@app.on_callback_query(filters.regex("^new_game$"))
async def new_game_handler(client: Client, query: CallbackQuery):
    """Start new game"""
    chat_id = query.message.chat.id
    game = LudoGame(chat_id, "cpu")
    games[chat_id] = game
    await query.message.delete()
    await send_game_update(query.message, game, " New Game! You are RED.\nRoll dice to begin.", is_new=True)
    await query.answer()

async def handle_cpu_turn(msg_obj, game: LudoGame):
    """Handle CPU turn"""
    await asyncio.sleep(1.5)  # Simulate thinking
    
    if game.turn != 1:
        return
    
    dice = game.roll_dice()
    valid = game.get_valid_moves(1)
    
    if not valid:
        msg = f"🤖 CPU rolled {dice}. No moves. Your turn!"
        game.turn = 0
        await send_game_update(msg_obj, game, msg)
        return
    
    # Simple AI: Prioritize finishing > coming out of base > capturing > advancing
    best_move = valid[0]
    for t in valid:
        pos = game.tokens[1][t]
        if pos + dice == 58:  # Can finish
            best_move = t
            break
        if pos == -1:  # Can come out
            best_move = t
    
    game.move_token(1, best_move)
    msg = f"🤖 CPU rolled {dice}. Moved Token {best_move+1}."
    
    if game.winner is None and dice != 6:
        game.turn = 0
    
    await send_game_update(msg_obj, game, msg)
    
    if game.turn == 1 and game.winner is None:
        await handle_cpu_turn(msg_obj, game)

if __name__ == "__main__":
    logger.info(" Axiom Ludo Bot V5 Started")
    app.run()
