#!/usr/bin/env python3
"""
Sudoku Telegram Bot - Pyrogram Version with Colored Buttons
Production-ready with beautiful UI & ButtonStyle
"""

import os
import sys
import json
import random
import logging
import copy
import io
from datetime import datetime
from typing import Dict, Optional, Tuple

from pyrogram import Client, filters
from pyrogram.types import Message, InlineKeyboardButton, InlineKeyboardMarkup, CallbackQuery, InputMediaPhoto
from pyrogram.enums import ButtonStyle
from PIL import Image, ImageDraw, ImageFont
import redis
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Config
API_ID = int(os.getenv("API_ID"))
API_HASH = os.getenv("API_HASH")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
REDIS_URL = os.getenv("REDIS_URL")
MAX_HINTS = 5
MAX_ERRORS = 10

# Initialize Pyrogram Client
app = Client("sudoku_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)

# Initialize Redis
try:
    redis_client = redis.from_url(REDIS_URL)
    redis_client.ping()
    logger.info("✅ Connected to Redis")
except:
    redis_client = None
    logger.warning("⚠️ Redis not available, using in-memory storage")

# Game storage
user_games: Dict[int, 'SudokuGame'] = {}


def get_random_style():
    """Returns random button style for variety"""
    return random.choice([ButtonStyle.SUCCESS, ButtonStyle.DANGER, ButtonStyle.PRIMARY])


class SudokuImageGenerator:
    """Generate beautiful Sudoku puzzle images"""
    def __init__(self):
        self.cell_size = 45
        self.grid_size = 9
        self.border = 3
        self.thick_border = 4
        
    def create_sudoku_image(self, puzzle: list, filled_cells: dict = None) -> io.BytesIO:
        if filled_cells is None:
            filled_cells = {}
        
        width = self.cell_size * self.grid_size + self.border * 2
        height = self.cell_size * self.grid_size + self.border * 2 + 100
        
        img = Image.new('RGB', (width, height), color='#0e1a23')
        draw = ImageDraw.Draw(img)
        
        try:
            font_large = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 24)
        except:
            font_large = ImageFont.load_default()
        
        draw.text((width // 2 - 50, 15), "SUDOKU", fill='#00d9ff', font=font_large)
        
        grid_start_x = self.border
        grid_start_y = self.border + 80
        
        for i in range(self.grid_size):
            for j in range(self.grid_size):
                x1 = grid_start_x + j * self.cell_size
                y1 = grid_start_y + i * self.cell_size
                x2 = x1 + self.cell_size
                y2 = y1 + self.cell_size
                
                num = puzzle[i][j]
                if (i, j) in filled_cells:
                    num = filled_cells[(i, j)]
                
                if num != 0:
                    cell_color = '#00cc66'
                    text_color = '#ffffff'
                else:
                    cell_color = '#cc3333' if (i + j) % 2 == 0 else '#992222'
                    text_color = '#ffffff'
                
                draw.rectangle([x1 + 1, y1 + 1, x2 - 1, y2 - 1], fill=cell_color)
                
                if num != 0:
                    text = str(num)
                    bbox = draw.textbbox((0, 0), text, font=font_large)
                    text_width = bbox[2] - bbox[0]
                    text_height = bbox[3] - bbox[1]
                    text_x = x1 + (self.cell_size - text_width) // 2
                    text_y = y1 + (self.cell_size - text_height) // 2
                    draw.text((text_x, text_y), text, fill=text_color, font=font_large)
        
        for i in range(4):
            pos = i * 3 * self.cell_size
            draw.line([(grid_start_x + pos, grid_start_y), (grid_start_x + pos, grid_start_y + 9 * self.cell_size)], fill='#ffffff', width=self.thick_border)
            draw.line([(grid_start_x, grid_start_y + pos), (grid_start_x + 9 * self.cell_size, grid_start_y + pos)], fill='#ffffff', width=self.thick_border)
        
        draw.rectangle([grid_start_x, grid_start_y, grid_start_x + 9 * self.cell_size, grid_start_y + 9 * self.cell_size], outline='#ffffff', width=2)
        
        img_bytes = io.BytesIO()
        img.save(img_bytes, format='PNG')
        img_bytes.seek(0)
        return img_bytes


class SudokuGame:
    def __init__(self, user_id: int, difficulty: str = 'medium'):
        self.user_id = user_id
        self.difficulty = difficulty
        self.puzzle = []
        self.solution = []
        self.initial_puzzle = []
        self.selected_cell: Optional[Tuple[int, int]] = None
        self.hints_used = 0
        self.errors = 0
        self.completed = False
        self.started_at = datetime.now()
        self.filled_cells = {}
        self.image_gen = SudokuImageGenerator()
    
    def generate_puzzle(self) -> bool:
        self.solution = self._generate_complete_grid()
        self.puzzle = [row[:] for row in self.solution]
        
        holes = {'easy': 35, 'medium': 45, 'hard': 55, 'expert': 64}.get(self.difficulty, 45)
        positions = [(i, j) for i in range(9) for j in range(9)]
        random.shuffle(positions)
        
        for i, j in positions[:holes]:
            self.puzzle[i][j] = 0
        
        self.initial_puzzle = [row[:] for row in self.puzzle]
        return True
    
    def _generate_complete_grid(self) -> list:
        base = [
            [1, 2, 3, 4, 5, 6, 7, 8, 9], [4, 5, 6, 7, 8, 9, 1, 2, 3], [7, 8, 9, 1, 2, 3, 4, 5, 6],
            [2, 3, 1, 5, 6, 4, 8, 9, 7], [5, 6, 4, 8, 9, 7, 2, 3, 1], [8, 9, 7, 2, 3, 1, 5, 6, 4],
            [3, 1, 2, 6, 4, 5, 9, 7, 8], [6, 4, 5, 9, 7, 8, 3, 1, 2], [9, 7, 8, 3, 1, 2, 6, 4, 5]
        ]
        grid = [row[:] for row in base]
        
        for _ in range(10):
            band = random.randint(0, 2)
            r1, r2 = band * 3 + random.randint(0, 2), band * 3 + random.randint(0, 2)
            grid[r1], grid[r2] = grid[r2], grid[r1]
            
            stack = random.randint(0, 2)
            c1, c2 = stack * 3 + random.randint(0, 2), stack * 3 + random.randint(0, 2)
            for i in range(9):
                grid[i][c1], grid[i][c2] = grid[i][c2], grid[i][c1]
        
        nums = list(range(1, 10))
        random.shuffle(nums)
        for i in range(9):
            for j in range(9):
                grid[i][j] = nums[grid[i][j] - 1]
        return grid
    
    def fill_cell(self, row: int, col: int, num: int) -> Tuple[bool, str]:
        if self.puzzle[row][col] != 0:
            return False, "Cell already filled!"
        if self.solution[row][col] != num:
            self.errors += 1
            return False, "Wrong! Try again."
        
        self.puzzle[row][col] = num
        self.filled_cells[(row, col)] = num
        
        if self.is_complete():
            self.completed = True
            return True, "🎉 PUZZLE COMPLETED!"
        return True, "✅ Correct!"
    
    def is_complete(self) -> bool:
        for i in range(9):
            for j in range(9):
                if self.puzzle[i][j] != self.solution[i][j]:
                    return False
        return True
    
    def get_hint(self) -> Tuple[Optional[Tuple], str]:
        empty_cells = [(i, j) for i in range(9) for j in range(9) if self.puzzle[i][j] == 0]
        if not empty_cells:
            return None, "No empty cells!"
        
        row, col = random.choice(empty_cells)
        correct_num = self.solution[row][col]
        self.puzzle[row][col] = correct_num
        self.filled_cells[(row, col)] = correct_num
        self.hints_used += 1
        return (row, col, correct_num), f"💡 Hint: ({row+1},{col+1}) = {correct_num}"
    
    def calculate_score(self) -> int:
        base_score = 1000
        hint_penalty = self.hints_used * 50
        error_penalty = self.errors * 20
        multiplier = {'easy': 1, 'medium': 2, 'hard': 3, 'expert': 4}.get(self.difficulty, 1)
        return max(0, (base_score - hint_penalty - error_penalty) * multiplier)


def create_button_grid(game: SudokuGame) -> list:
    """Create Pyrogram inline keyboard with ButtonStyle"""
    keyboard = []
    
    for i in range(9):
        row_buttons = []
        for j in range(9):
            num = game.puzzle[i][j]
            if (i, j) in game.filled_cells:
                num = game.filled_cells[(i, j)]
            
            cell_id = f"c{i}{j}"
            
            if num == 0:
                # Empty cell -> RED (DANGER)
                btn = InlineKeyboardButton("", callback_data=cell_id, style=ButtonStyle.DANGER)
            else:
                # Filled cell -> GREEN (SUCCESS)
                btn = InlineKeyboardButton(f"{num}", callback_data=cell_id, style=ButtonStyle.SUCCESS)
            
            row_buttons.append(btn)
        keyboard.append(row_buttons)
        
        if (i + 1) % 3 == 0 and i < 8:
            keyboard.append([InlineKeyboardButton("━━━━━━┼━━━", callback_data=f"sep{i}")])
    
    keyboard.append([InlineKeyboardButton("──────", callback_data="sep_num")])
    
    number_row = []
    for num in range(1, 10):
        # Numbers -> BLUE (PRIMARY)
        number_row.append(InlineKeyboardButton(f" {num} ", callback_data=f"n{num}", style=ButtonStyle.PRIMARY))
    keyboard.append(number_row)
    
    keyboard.append([
        InlineKeyboardButton("💡 Hint", callback_data="hint", style=get_random_style()),
        InlineKeyboardButton("🔄 New Game", callback_data="newgame", style=get_random_style())
    ])
    
    return keyboard


async def send_game_image(message_or_query, game: SudokuGame, is_callback: bool = False):
    """Send or edit Sudoku image with styled buttons"""
    img_bytes = game.image_gen.create_sudoku_image(puzzle=game.initial_puzzle, filled_cells=game.filled_cells)
    keyboard = create_button_grid(game)
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    difficulty_emoji = {'easy': '🟢', 'medium': '🟡', 'hard': '', 'expert': '🔴'}.get(game.difficulty, '🟡')
    caption = (
        f"{difficulty_emoji} *SUDOKU - {game.difficulty.title()}*\n"
        f"━━━━━━━━━━━━━━━━\n\n"
        f"💡 *Hints Left:* {MAX_HINTS - game.hints_used}\n"
        f"❌ *Errors:* {game.errors}/{MAX_ERRORS}\n\n"
        f"🎮 *How to Play:*\n"
        f"1. Tap 🔴 to select empty cell\n"
        f"2. Tap number (1-9) to fill\n"
        f"3. ✅ Green = Filled correctly\n\n"
        f"💡 Use /hint if stuck!"
    )
    
    if is_callback:
        await message_or_query.edit_message_media(
            media=InputMediaPhoto(media=img_bytes, caption=caption, parse_mode="Markdown"),
            reply_markup=reply_markup
        )
    else:
        await message_or_query.reply_photo(photo=img_bytes, caption=caption, reply_markup=reply_markup, parse_mode="Markdown")


# ================= COMMANDS =================

@app.on_message(filters.command("start"))
async def start_cmd(client: Client, message: Message):
    welcome_text = (
        "🎮 *SUDOKU MASTER BOT*\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "🧩 *Welcome to the ultimate Sudoku experience!*\n\n"
        "*🎯 How to Play:*\n"
        "1️⃣ Start a game with /new\n"
        "2️⃣ Tap any 🔴 (empty) cell\n"
        "3️⃣ Select a number (1-9)\n"
        "4️⃣ Complete the grid!\n\n"
        "*📝 Commands:*\n"
        "/new - Start new game (medium)\n"
        "/easy - Easy puzzle\n"
        "/medium - Medium puzzle\n"
        "/hard - Hard puzzle\n"
        "/expert - Expert puzzle\n"
        "/hint - Get a hint\n"
        "/solve - Show solution\n"
        "/stats - Your statistics\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "🧠 *Ready to challenge your brain?*"
    )
    await message.reply_text(welcome_text, parse_mode="Markdown")


@app.on_message(filters.command(["new", "easy", "medium", "hard", "expert"]))
async def new_game_cmd(client: Client, message: Message):
    cmd = message.command[0].lower()
    difficulty = 'medium' if cmd == 'new' else cmd
    
    user_id = message.from_user.id
    game = SudokuGame(user_id, difficulty)
    game.generate_puzzle()
    user_games[user_id] = game
    
    if redis_client:
        try:
            redis_client.setex(f"game:{user_id}", 3600, json.dumps({
                'puzzle': game.puzzle, 'solution': game.solution,
                'initial': game.initial_puzzle, 'difficulty': difficulty,
                'hints': game.hints_used, 'errors': game.errors,
                'filled_cells': {f"{k[0]},{k[1]}": v for k, v in game.filled_cells.items()}
            }))
        except Exception as e:
            logger.error(f"Redis save error: {e}")
    
    await send_game_image(message, game, is_callback=False)


@app.on_message(filters.command("hint"))
async def hint_cmd(client: Client, message: Message):
    user_id = message.from_user.id
    if user_id not in user_games:
        return await message.reply_text("❌ No active game!")
    
    game = user_games[user_id]
    if game.hints_used >= MAX_HINTS:
        return await message.reply_text("⛔ No hints remaining!")
    
    _, msg = game.get_hint()
    await message.reply_text(msg)
    await send_game_image(message, game, is_callback=False)


@app.on_message(filters.command("solve"))
async def solve_cmd(client: Client, message: Message):
    user_id = message.from_user.id
    if user_id not in user_games:
        return await message.reply_text("❌ No active game!")
    
    game = user_games[user_id]
    for i in range(9):
        for j in range(9):
            game.filled_cells[(i, j)] = game.solution[i][j]
    
    await message.reply_text("📋 *SOLUTION:* All cells filled!", parse_mode="Markdown")
    await send_game_image(message, game, is_callback=False)


# ================= CALLBACKS =================

@app.on_callback_query(filters.regex(r"^(c\d{2}|n\d|hint|newgame|sep)"))
async def button_callback(client: Client, query: CallbackQuery):
    user_id = query.from_user.id
    if user_id not in user_games:
        return await query.answer("No active game! Use /new", show_alert=True)
    
    game = user_games[user_id]
    data = query.data
    
    if data.startswith("c") and len(data) == 3:
        row, col = int(data[1]), int(data[2])
        if game.initial_puzzle[row][col] != 0:
            return await query.answer("🔒 This cell is fixed!", show_alert=True)
        
        game.selected_cell = (row, col)
        await query.answer(f"Selected: Row {row+1}, Col {col+1}\nNow tap a number!")
        
    elif data.startswith("n"):
        if game.selected_cell is None:
            return await query.answer("⚠️ First select a 🔴 cell!", show_alert=True)
        
        num = int(data[1])
        row, col = game.selected_cell
        success, msg = game.fill_cell(row, col, num)
        
        if success:
            await query.answer(msg)
            game.selected_cell = None
            
            if game.completed:
                score = game.calculate_score()
                await query.message.reply_text(
                    f"🏆 *CONGRATULATIONS!*\n\n"
                    f"✅ *Puzzle Solved!*\n"
                    f"📊 Difficulty: {game.difficulty.title()}\n"
                    f"💡 Hints used: {game.hints_used}\n"
                    f"❌ Errors: {game.errors}\n"
                    f"⭐ Score: {score}\n\n"
                    f"Play again: /new",
                    parse_mode="Markdown"
                )
            await send_game_image(query.message, game, is_callback=True)
        else:
            await query.answer(f"❌ {msg}", show_alert=True)
            
    elif data == "hint":
        if game.hints_used >= MAX_HINTS:
            return await query.answer("⛔ No hints left!", show_alert=True)
        _, msg = game.get_hint()
        await query.answer(msg)
        await send_game_image(query.message, game, is_callback=True)
        
    elif data == "newgame":
        await query.answer("Starting new game... Use /new")
        
    elif data.startswith("sep"):
        await query.answer()


# ================= MAIN =================
if __name__ == "__main__":
    if not BOT_TOKEN:
        logger.error("❌ TELEGRAM_BOT_TOKEN not found in .env!")
        sys.exit(1)
    
    logger.info("🤖 Pyrogram Sudoku Bot starting...")
    app.run()
