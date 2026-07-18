#!/usr/bin/env python3
"""
Axiom Ludo Bot V3 - REAL LUDO DESIGN + DICE EMOJI + URL BUTTONS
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
    FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
    FONT_SMALL = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 16)
except:
    FONT = ImageFont.load_default()
    FONT_SMALL = ImageFont.load_default()

games: Dict[int, dict] = {}

# REAL LUDO PATH (Like physical board)
# Red path (bottom to top, then right)
PATH_RED = []
for c in range(1, 6): PATH_RED.append((6, c))  # Red home stretch out
PATH_RED.extend([(5,6),(4,6),(3,6),(2,6),(1,6),(0,6),(0,7),(0,8)])
for r in range(1, 6): PATH_RED.append((r, 8))
PATH_RED.extend([(6,9),(6,10),(6,11),(6,12),(6,13),(6,14)])

# Green path (right to bottom, then left)
PATH_GREEN = []
for c in range(13, 8, -1): PATH_GREEN.append((8, c))
PATH_GREEN.extend([(9,8),(10,8),(11,8),(12,8),(13,8),(14,8),(14,7),(14,6)])
for r in range(13, 8, -1): PATH_GREEN.append((r, 6))
PATH_GREEN.extend([(8,5),(8,4),(8,3),(8,2),(8,1),(8,0),(7,0),(6,0)])

# Complete path (52 steps)
PATH = PATH_RED + PATH_GREEN[:26]

HOME_RED = [(7,i) for i in range(1,7)]
HOME_GREEN = [(7,i) for i in range(13,7,-1)]
BASE_R = [(1,1),(1,4),(4,1),(4,4)]
BASE_G = [(10,10),(10,13),(13,10),(13,13)]
SAFE = {0, 8, 13, 21, 26, 34, 39, 47}  # Star positions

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

#!/usr/bin/env python3
"""
Axiom Ludo Bot - CORRECT BOARD POSITIONS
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
    FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
    FONT_SMALL = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 16)
except:
    FONT = ImageFont.load_default()
    FONT_SMALL = ImageFont.load_default()

games: Dict[int, dict] = {}

# Standard Ludo path coordinates (clockwise)
PATH = [
    # Red path from bottom-left (6,1) to (6,5), then up
    (6,1),(6,2),(6,3),(6,4),(6,5),
    (5,6),(4,6),(3,6),(2,6),(1,6),(0,6),
    (0,7),(0,8),
    # Top to right
    (1,8),(2,8),(3,8),(4,8),(5,8),
    (6,9),(6,10),(6,11),(6,12),(6,13),(6,14),
    (7,14),(8,14),
    # Right to bottom
    (8,13),(8,12),(8,11),(8,10),(8,9),
    (9,8),(10,8),(11,8),(12,8),(13,8),(14,8),
    (14,7),(14,6),
    # Bottom to left
    (13,6),(12,6),(11,6),(10,6),(9,6),
    (8,5),(8,4),(8,3),(8,2),(8,1),(8,0),
    (7,0),(6,0)
]

HOME_RED = [(7,1),(7,2),(7,3),(7,4),(7,5),(7,6)]
HOME_GREEN = [(1,8),(2,8),(3,8),(4,8),(5,8),(6,8)]
HOME_YELLOW = [(6,1),(6,2),(6,3),(6,4),(6,5),(6,6)]
HOME_BLUE = [(8,6),(8,7),(8,8),(8,9),(8,10),(8,11)]

BASE_RED = [(10,1),(10,4),(13,1),(13,4)]  # Bottom-Left
BASE_GREEN = [(1,10),(1,13),(4,10),(4,13)]  # Top-Right
BASE_YELLOW = [(1,1),(1,4),(4,1),(4,4)]  # Top-Left
BASE_BLUE = [(10,10),(10,13),(13,10),(13,13)]  # Bottom-Right

SAFE = {0, 8, 13, 21, 26, 34, 39, 47}

class LudoGame:
    def __init__(self, chat_id: int, board_msg_id: int):
        self.chat_id = chat_id
        self.board_msg_id = board_msg_id
        self.players = {}
        self.player_names = {}
        self.turn = 0  # 0=Red, 1=Green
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

def draw_ludo_board(g: LudoGame) -> io.BytesIO:
    """Draw CORRECT Ludo board like standard chart"""
    size = 600
    cell = size // 15
    img = Image.new('RGB', (size, size), '#fff')
    d = ImageDraw.Draw(img)
    
    # Draw grid
    for i in range(16):
        for j in range(16):
            d.rectangle([j*cell, i*cell, (j+1)*cell, (i+1)*cell], fill='#fff', outline='#ccc')
    
    # YELLOW BASE - TOP LEFT (Rows 0-5, Cols 0-5)
    d.rectangle([0, 0, 6*cell, 6*cell], fill='#ffff00', outline='#cccc00', width=3)
    # Yellow dice dots (black)
    for dy, dx in [(1,1), (1,4), (4,1), (4,4)]:
        d.ellipse([dx*cell+cell//2-10, dy*cell+cell//2-10, 
                   dx*cell+cell//2+10, dy*cell+cell//2+10], fill='#000')
    
    # GREEN BASE - TOP RIGHT (Rows 0-5, Cols 9-14)
    d.rectangle([9*cell, 0, 15*cell, 6*cell], fill='#00ff00', outline='#00cc00', width=3)
    # Green dice dots (white)
    for dy, dx in [(1,10), (1,13), (4,10), (4,13)]:
        d.ellipse([dx*cell+cell//2-10, dy*cell+cell//2-10,
                   dx*cell+cell//2+10, dy*cell+cell//2+10], fill='#fff')
    
    # RED BASE - BOTTOM LEFT (Rows 9-14, Cols 0-5)
    d.rectangle([0, 9*cell, 6*cell, 15*cell], fill='#ff0000', outline='#cc0000', width=3)
    # Red dice dots (white)
    for dy, dx in [(10,1), (10,4), (13,1), (13,4)]:
        d.ellipse([dx*cell+cell//2-10, dy*cell+cell//2-10,
                   dx*cell+cell//2+10, dy*cell+cell//2+10], fill='#fff')
    
    # BLUE BASE - BOTTOM RIGHT (Rows 9-14, Cols 9-14)
    d.rectangle([9*cell, 9*cell, 15*cell, 15*cell], fill='#0000ff', outline='#0000cc', width=3)
    # Blue dice dots (white)
    for dy, dx in [(10,10), (10,13), (13,10), (13,13)]:
        d.ellipse([dx*cell+cell//2-10, dy*cell+cell//2-10,
                   dx*cell+cell//2+10, dy*cell+cell//2+10], fill='#fff')
    
    # RED HOME STRETCH - Row 7, Cols 1-6 (from Red base to center)
    for c in range(1, 7):
        d.rectangle([c*cell+2, 7*cell+2, (c+1)*cell-2, 8*cell-2], fill='#ff9999', outline='#ff6666')
    
    # GREEN HOME STRETCH - Col 7, Rows 1-6 (from Green base to center)
    for r in range(1, 7):
        d.rectangle([7*cell+2, r*cell+2, 8*cell-2, (r+1)*cell-2], fill='#99ff99', outline='#66ff66')
    
    # YELLOW HOME STRETCH - Row 6, Cols 1-5 (from Yellow to center)
    for c in range(1, 6):
        d.rectangle([c*cell+2, 6*cell+2, (c+1)*cell-2, 7*cell-2], fill='#ffff99', outline='#ffff66')
    
    # BLUE HOME STRETCH - Col 8, Rows 9-13 (from Blue to center)
    for r in range(9, 14):
        d.rectangle([8*cell+2, r*cell+2, 9*cell-2, (r+1)*cell-2], fill='#9999ff', outline='#6666ff')
    
    # PATH CELLS
    for idx, (r, c) in enumerate(PATH):
        if idx in SAFE:
            # Star positions - white with star symbol
            d.rectangle([c*cell+2, r*cell+2, (c+1)*cell-2, (r+1)*cell-2], fill='#fff', outline='#000', width=2)
            cx, cy = c*cell + cell//2, r*cell + cell//2
            # Draw star
            d.polygon([(cx, cy-5), (cx+2, cy-2), (cx+5, cy), (cx+2, cy+2),
                      (cx, cy+5), (cx-2, cy+2), (cx-5, cy), (cx-2, cy-2)], fill='gold')
        elif idx < 26:
            # Red path (first half)
            d.rectangle([c*cell+2, r*cell+2, (c+1)*cell-2, (r+1)*cell-2], fill='#ffcccc', outline='#ff9999')
        else:
            # Green path (second half)
            d.rectangle([c*cell+2, r*cell+2, (c+1)*cell-2, (r+1)*cell-2], fill='#ccffcc', outline='#99ff99')
    
    # CENTER - Four triangles
    d.polygon([(6*cell, 6*cell), (9*cell, 6*cell), (7.5*cell, 7.5*cell)], fill='#ffff99')  # Yellow
    d.polygon([(6*cell, 9*cell), (9*cell, 9*cell), (7.5*cell, 7.5*cell)], fill='#99ff99')  # Green
    d.polygon([(6*cell, 6*cell), (6*cell, 9*cell), (7.5*cell, 7.5*cell)], fill='#ff9999')  # Red
    d.polygon([(9*cell, 6*cell), (9*cell, 9*cell), (7.5*cell, 7.5*cell)], fill='#9999ff')  # Blue
    
    # Draw TOKENS
    for p in [0, 1]:  # 0=Red, 1=Green
        color = '#ff0000' if p == 0 else '#00ff00'
        for i, pos in enumerate(g.tokens[p]):
            if pos == 58: continue
            if pos == -1:
                # In base
                y, x = BASE_RED[i] if p == 0 else BASE_GREEN[i]
            elif pos >= 52:
                # In home stretch
                idx = pos - 52
                if p == 0:
                    coords = [(7,1), (7,2), (7,3), (7,4), (7,5), (7,6)]
                else:
                    coords = [(1,7), (2,7), (3,7), (4,7), (5,7), (6,7)]
                y, x = coords[idx] if idx < len(coords) else (7, 1)
            else:
                # On path
                y, x = PATH[pos]
            
            cx = x * cell + cell//2
            cy = y * cell + cell//2
            d.ellipse([cx-18, cy-18, cx+18, cy+18], fill=color, outline='#fff', width=3)
            d.text((cx-6, cy-10), str(i+1), fill='#fff', font=FONT_SMALL)
    
    # Turn indicator
    turn = "RED TURN" if g.turn == 0 else "GREEN TURN"
    turn_color = '#ff0000' if g.turn == 0 else '#00ff00'
    d.rectangle([0, 0, 200, 40], fill='#000')
    d.text((10, 10), turn, fill=turn_color, font=FONT)
    
    if g.dice > 0:
        d.rectangle([400, 0, 600, 40], fill='#000')
        d.text((420, 10), f"DICE: {g.dice}", fill='#fff', font=FONT)
    
    buf = io.BytesIO()
    img.save(buf, 'PNG')
    buf.seek(0)
    return buf

async def update_board_message(game: LudoGame):
    """Update board message"""
    try:
        img = draw_real_ludo_board(game)
        
        if game.winner:
            winner = game.player_names.get(game.winner, "Unknown")
            caption = f"🏆 {winner} WINS!"
        else:
            player = game.player_names.get(game.turn, "Unknown")
            turn = "🔴 RED" if game.turn == 0 else "🟢 GREEN"
            caption = f"{turn}'s TURN - {player}\nDice: {game.dice if game.dice > 0 else 'Roll 🎲'}"
        
        # Token selection buttons if waiting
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
    chat_id = message.chat.id
    if chat_id in games:
        return await message.reply("❌ Game already active!")
    
    game = LudoGame(chat_id, 0)
    game.players[0] = message.from_user.id
    game.player_names[0] = message.from_user.first_name
    
    img = draw_real_ludo_board(game)
    board_msg = await app.send_photo(
        chat_id,
        photo=img,
        caption=f" NEW LUDO GAME!\n🔴 Red: {message.from_user.first_name}\n🟢 Green: Waiting...\n\nUse /joinludo to join",
    )
    
    game.board_msg_id = board_msg.id
    games[chat_id] = game
    
    # URL button to jump to board
    board_url = f"https://t.me/c/{str(chat_id).replace('-100', '')}/{board_msg.id}"
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🎮 View Board", url=board_url)]])
    await message.reply("✅ Game created! Use /joinludo to invite friend.", reply_markup=keyboard)

@app.on_message(filters.command("joinludo"))
async def join_ludo(client: Client, message: Message):
    chat_id = message.chat.id
    if chat_id not in games:
        return await message.reply("❌ No active game!")
    
    game = games[chat_id]
    if game.players.get(1):
        return await message.reply("⛔ Game already full!")
    if message.from_user.id == game.players[0]:
        return await message.reply(" You created the game!")
    
    game.players[1] = message.from_user.id
    game.player_names[1] = message.from_user.first_name
    
    await message.reply(f"✅ {message.from_user.first_name} joined as GREEN!\n\n Red's turn - Send 🎲 or type /roll")
    await update_board_message(game)

@app.on_message(filters.regex(r"") | filters.command("roll"))
async def roll_dice(client: Client, message: Message):
    """Handle dice roll via emoji or command"""
    chat_id = message.chat.id
    if chat_id not in games:
        return
    
    game = games[chat_id]
    if not game.players.get(1):
        return await message.reply("⏳ Waiting for second player!")
    if message.from_user.id != game.players[game.turn]:
        current = game.player_names[game.turn]
        return await message.reply(f"⛔ Not your turn! {current}'s turn.")
    if game.waiting_token:
        return await message.reply("⏳ Select a token first!")
    
    dice = game.roll()
    moves = game.valid_moves(game.turn)
    player = game.player_names[game.turn]
    turn = "🔴 Red" if game.turn == 0 else "🟢 Green"
    
    # URL to board message
    board_url = f"https://t.me/c/{str(chat_id).replace('-100', '')}/{game.board_msg_id}"
    
    if not moves:
        text = f"🎲 {turn} {player} rolled {dice}\n❌ No valid moves! "
        if dice != 6:
            text += "Turn skipped."
            game.turn = 1 - game.turn
            next_player = game.player_names[game.turn]
            next_turn = " Red" if game.turn == 0 else "🟢 Green"
            text += f"\n➡️ {next_turn} {next_player}'s turn - Send 🎲"
        else:
            text += " Roll again! Send 🎲"
        
        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🎮 View Board", url=board_url)]])
        await message.reply(text, reply_markup=keyboard)
    elif len(moves) == 1 and dice != 6:
        game.move(game.turn, moves[0])
        text = f"🎲 {turn} {player} rolled {dice}\n✅ Auto-moved Token {moves[0]+1}"
        
        if game.winner:
            winner = game.player_names[game.winner]
            text = f"🏆 {winner} WINS!"
            del games[chat_id]
        elif dice != 6:
            game.turn = 1 - game.turn
            next_player = game.player_names[game.turn]
            next_turn = " Red" if game.turn == 0 else "🟢 Green"
            text += f"\n➡️ {next_turn} {next_player}'s turn - Send 🎲"
        else:
            text += " Roll again! Send 🎲"
        
        keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🎮 View Board", url=board_url)]])
        await message.reply(text, reply_markup=keyboard)
        await update_board_message(game)
    else:
        game.waiting_token = True
        valid = ", ".join(str(m+1) for m in moves)
        text = f"🎲 {turn} {player} rolled {dice}\n✅ Valid tokens: {valid}\n\n👇 Select token from board:"
        
        # Show token buttons
        btns = [[InlineKeyboardButton(f"Token {m+1}", callback_data=f"token_{m}")] for m in moves]
        btns.append([InlineKeyboardButton("🎮 View Board", url=board_url)])
        keyboard = InlineKeyboardMarkup(btns)
        await message.reply(text, reply_markup=keyboard)

@app.on_callback_query(filters.regex("^token_(\d+)$"))
async def move_token(client: Client, query: CallbackQuery):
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
    
    player = game.player_names[game.turn]
    turn = " Red" if game.turn == 0 else " Green"
    text = f"✅ {turn} {player} moved Token {token_idx+1}!"
    
    if game.winner:
        winner = game.player_names[game.winner]
        text = f"🏆 {winner} WINS!"
        del games[chat_id]
    elif game.dice != 6:
        game.turn = 1 - game.turn
        next_player = game.player_names[game.turn]
        next_turn = "🔴 Red" if game.turn == 0 else "🟢 Green"
        text += f"\n➡️ {next_turn} {next_player}'s turn - Send 🎲"
    else:
        text += " Roll again! Send "
    
    board_url = f"https://t.me/c/{str(chat_id).replace('-100', '')}/{game.board_msg_id}"
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("🎮 View Board", url=board_url)]])
    await app.send_message(chat_id, text, reply_markup=keyboard)
    await update_board_message(game)
    await query.answer()

@app.on_message(filters.command("start"))
async def cmd_help(client: Client, message: Message):
    text = (
        "🎮 Ludo Bot - Real Ludo!\n\n"
        "/newludo - Create game\n"
        "/joinludo - Join as Green\n"
        "Send 🎲 - Roll dice\n\n"
        "**Features:**\n"
        "- Real Ludo board design\n"
        "- Dice emoji roll\n"
        "- URL buttons to jump to board\n"
        "- No spam, clean game!"
    )
    await message.reply(text, parse_mode=ParseMode.MARKDOWN)

if __name__ == "__main__":
    logger.info(" Ludo Bot V3 Started - Real Design + URL Buttons")
    app.run()
