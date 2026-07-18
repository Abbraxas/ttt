#!/usr/bin/env python3
"""
Axiom Sudoku Bot - Production Ready Pyrogram Version
=====================================================
Features:
- 9x9 Interactive Grid with Colored Buttons (Red for empty, Green for filled)
- Programmatic Puzzle Generation (No API costs, infinite unique puzzles)
- PIL-based Image Generation for beautiful Sudoku rendering
- Strict Access Control (Only the game starter can play)
- Redis Integration for session persistence
- Detailed Logging and Error Handling
"""

import os
import sys
import json
import random
import logging
import copy
import io
from datetime import datetime
from typing import Dict, Optional, Tuple, Any

# Pyrogram Imports
from pyrogram import Client, filters
from pyrogram.types import Message, InlineKeyboardButton, InlineKeyboardMarkup, CallbackQuery, InputMediaPhoto
from pyrogram.enums import ButtonStyle, ParseMode

# Image Generation Imports
from PIL import Image, ImageDraw, ImageFont

# Database & Config Imports
import redis
from dotenv import load_dotenv

# ==============================================================================
# 1. CONFIGURATION & LOGGING SETUP
# ==============================================================================

# Load environment variables from .env file
load_dotenv()

# Configure detailed logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO,
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

# Load and validate configuration variables
try:
    API_ID = int(os.getenv("API_ID", 0))
    API_HASH = os.getenv("API_HASH", "")
    BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")
    
    if not API_ID or not API_HASH or not BOT_TOKEN:
        logger.error("❌ CRITICAL: API_ID, API_HASH, or BOT_TOKEN is missing in .env file!")
        sys.exit(1)
except ValueError as e:
    logger.error(f"❌ Configuration Error: {e}")
    sys.exit(1)

# Game Constants
MAX_HINTS = 5
MAX_ERRORS = 10

# ==============================================================================
# 2. CLIENT & DATABASE INITIALIZATION
# ==============================================================================

# Initialize Pyrogram Client
app = Client(
    "axiom_sudoku_bot",
    api_id=API_ID,
    api_hash=API_HASH,
    bot_token=BOT_TOKEN,
    workdir="."
)

# Initialize Redis Client with error handling
redis_client: Optional[redis.Redis] = None
try:
    redis_client = redis.from_url(REDIS_URL, decode_responses=True)
    redis_client.ping()
    logger.info("✅ Successfully connected to Redis")
except Exception as e:
    redis_client = None
    logger.warning(f"⚠️ Redis connection failed: {e}. Falling back to in-memory storage.")

# In-memory game state storage (Fallback if Redis is unavailable)
# Structure: { user_id: { "game": SudokuGame, "starter_id": int } }
user_games: Dict[int, Dict[str, Any]] = {}

# ==============================================================================
# 3. SUDOKU IMAGE GENERATOR CLASS
# ==============================================================================

class SudokuImageGenerator:
    """
    Handles the generation of beautiful, colored Sudoku puzzle images using PIL.
    """
    def __init__(self):
        self.cell_size = 45
        self.grid_size = 9
        self.border = 3
        self.thick_border = 4
        
    def create_sudoku_image(self, puzzle: list, filled_cells: dict = None) -> io.BytesIO:
        """
        Generates a PNG image of the Sudoku grid with colored cells.
        Red/Dark Red for empty cells, Green for filled cells.
        """
        if filled_cells is None:
            filled_cells = {}
        
        # Calculate total image dimensions
        width = (self.cell_size * self.grid_size) + (self.border * 2)
        height = (self.cell_size * self.grid_size) + (self.border * 2) + 100  # Extra space for header
        
        # Create base image with dark theme background
        img = Image.new('RGB', (width, height), color='#0e1a23')
        draw = ImageDraw.Draw(img)
        
        # Load fonts with fallback to default if custom font is missing
        try:
            font_large = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 24)
        except IOError:
            font_large = ImageFont.load_default()
        
        # Draw Header Text
        draw.text((width // 2 - 50, 15), "SUDOKU", fill='#00d9ff', font=font_large)
        
        grid_start_x = self.border
        grid_start_y = self.border + 80
        
        # Draw individual cells
        for i in range(self.grid_size):
            for j in range(self.grid_size):
                x1 = grid_start_x + (j * self.cell_size)
                y1 = grid_start_y + (i * self.cell_size)
                x2 = x1 + self.cell_size
                y2 = y1 + self.cell_size
                
                # Determine the number to display
                num = puzzle[i][j]
                if (i, j) in filled_cells:
                    num = filled_cells[(i, j)]
                
                # Determine cell color based on state
                if num != 0:
                    cell_color = '#00cc66'      # Green for filled
                    text_color = '#ffffff'
                else:
                    cell_color = '#cc3333' if (i + j) % 2 == 0 else '#992222'  # Red variants for empty
                    text_color = '#ffffff'
                
                # Draw the cell rectangle
                draw.rectangle([x1 + 1, y1 + 1, x2 - 1, y2 - 1], fill=cell_color)
                
                # Draw the number if it exists
                if num != 0:
                    text = str(num)
                    bbox = draw.textbbox((0, 0), text, font=font_large)
                    text_width = bbox[2] - bbox[0]
                    text_height = bbox[3] - bbox[1]
                    text_x = x1 + (self.cell_size - text_width) // 2
                    text_y = y1 + (self.cell_size - text_height) // 2
                    draw.text((text_x, text_y), text, fill=text_color, font=font_large)
        
        # Draw thick borders for 3x3 subgrids
        for i in range(4):
            pos = i * 3 * self.cell_size
            # Vertical thick lines
            draw.line([(grid_start_x + pos, grid_start_y), (grid_start_x + pos, grid_start_y + 9 * self.cell_size)], fill='#ffffff', width=self.thick_border)
            # Horizontal thick lines
            draw.line([(grid_start_x, grid_start_y + pos), (grid_start_x + 9 * self.cell_size, grid_start_y + pos)], fill='#ffffff', width=self.thick_border)
        
        # Draw outer boundary
        draw.rectangle([grid_start_x, grid_start_y, grid_start_x + 9 * self.cell_size, grid_start_y + 9 * self.cell_size], outline='#ffffff', width=2)
        
        # Save to bytes buffer
        img_bytes = io.BytesIO()
        img.save(img_bytes, format='PNG')
        img_bytes.seek(0)
        return img_bytes

# ==============================================================================
# 4. SUDOKU GAME LOGIC CLASS
# ==============================================================================

class SudokuGame:
    """
    Manages the state, logic, and rules of a single Sudoku game instance.
    """
    def __init__(self, user_id: int, starter_id: int, starter_name: str, difficulty: str = 'medium'):
        self.user_id = user_id
        self.starter_id = starter_id
        self.starter_name = starter_name
        self.difficulty = difficulty
        self.puzzle = []
        self.solution = []
        self.initial_puzzle = []
        self.selected_cell: Optional[Tuple[int, int]] = None
        self.hints_used = 0
        self.errors = 0
        self.completed = False
        self.filled_cells = {}
        self.image_gen = SudokuImageGenerator()
    
    def generate_puzzle(self) -> None:
        """Generates a unique Sudoku puzzle based on difficulty."""
        self.solution = self._generate_complete_grid()
        self.puzzle = [row[:] for row in self.solution]
        
        # Define number of holes based on difficulty
        holes_map = {'easy': 35, 'medium': 45, 'hard': 55, 'expert': 64}
        holes = holes_map.get(self.difficulty, 45)
        
        # Randomly remove numbers to create the puzzle
        positions = [(i, j) for i in range(9) for j in range(9)]
        random.shuffle(positions)
        
        for i, j in positions[:holes]:
            self.puzzle[i][j] = 0
        
        self.initial_puzzle = [row[:] for row in self.puzzle]
        logger.info(f"Generated {self.difficulty} puzzle for user {self.user_id}")
    
    def _generate_complete_grid(self) -> list:
        """Creates a valid, complete 9x9 Sudoku grid using base pattern shuffling."""
        base = [
            [1, 2, 3, 4, 5, 6, 7, 8, 9], [4, 5, 6, 7, 8, 9, 1, 2, 3], [7, 8, 9, 1, 2, 3, 4, 5, 6],
            [2, 3, 1, 5, 6, 4, 8, 9, 7], [5, 6, 4, 8, 9, 7, 2, 3, 1], [8, 9, 7, 2, 3, 1, 5, 6, 4],
            [3, 1, 2, 6, 4, 5, 9, 7, 8], [6, 4, 5, 9, 7, 8, 3, 1, 2], [9, 7, 8, 3, 1, 2, 6, 4, 5]
        ]
        grid = [row[:] for row in base]
        
        # Shuffle rows within the same 3-row band
        for _ in range(10):
            band = random.randint(0, 2)
            r1, r2 = (band * 3) + random.randint(0, 2), (band * 3) + random.randint(0, 2)
            grid[r1], grid[r2] = grid[r2], grid[r1]
            
            # Shuffle columns within the same 3-column stack
            stack = random.randint(0, 2)
            c1, c2 = (stack * 3) + random.randint(0, 2), (stack * 3) + random.randint(0, 2)
            for i in range(9):
                grid[i][c1], grid[i][c2] = grid[i][c2], grid[i][c1]
        
        # Shuffle the actual numbers (1-9 mapping) for infinite variety
        nums = list(range(1, 10))
        random.shuffle(nums)
        for i in range(9):
            for j in range(9):
                grid[i][j] = nums[grid[i][j] - 1]
                
        return grid
    
    def fill_cell(self, row: int, col: int, num: int) -> Tuple[bool, str]:
        """Attempts to fill a cell. Returns (success: bool, message: str)."""
        if self.puzzle[row][col] != 0:
            return False, "Cell already filled!"
            
        if self.solution[row][col] != num:
            self.errors += 1
            return False, "Wrong number! Try again."
        
        # Valid move
        self.puzzle[row][col] = num
        self.filled_cells[(row, col)] = num
        
        if self.is_complete():
            self.completed = True
            return True, "🎉 PUZZLE COMPLETED!"
            
        return True, "✅ Correct!"
    
    def is_complete(self) -> bool:
        """Checks if the current puzzle state matches the solution."""
        for i in range(9):
            for j in range(9):
                if self.puzzle[i][j] != self.solution[i][j]:
                    return False
        return True
    
    def get_hint(self) -> Tuple[Optional[Tuple], str]:
        """Reveals one random empty cell. Returns (coords, message)."""
        empty_cells = [(i, j) for i in range(9) for j in range(9) if self.puzzle[i][j] == 0]
        if not empty_cells:
            return None, "No empty cells remaining!"
        
        row, col = random.choice(empty_cells)
        correct_num = self.solution[row][col]
        
        self.puzzle[row][col] = correct_num
        self.filled_cells[(row, col)] = correct_num
        self.hints_used += 1
        
        return (row, col, correct_num), f"💡 Hint: Row {row+1}, Col {col+1} = {correct_num}"
    
    def calculate_score(self) -> int:
        """Calculates final score based on difficulty, hints, and errors."""
        base_score = 1000
        hint_penalty = self.hints_used * 50
        error_penalty = self.errors * 20
        multiplier = {'easy': 1, 'medium': 2, 'hard': 3, 'expert': 4}.get(self.difficulty, 1)
        
        final_score = (base_score - hint_penalty - error_penalty) * multiplier
        return max(0, final_score)

# ==============================================================================
# 5. UI & KEYBOARD GENERATION
# ==============================================================================

def create_button_grid(game: SudokuGame) -> list:
    """
    Creates the 9x9 inline keyboard grid with proper ButtonStyles.
    - Red (DANGER) for empty cells
    - Green (SUCCESS) for filled cells
    - Blue (PRIMARY) for number selection
    """
    keyboard = []
    
    # 1. Generate the 9x9 Grid (NO internal separators, clean 9x9 layout)
    for i in range(9):
        row_buttons = []
        for j in range(9):
            num = game.puzzle[i][j]
            if (i, j) in game.filled_cells:
                num = game.filled_cells[(i, j)]
            
            cell_id = f"c{i}{j}"
            
            if num == 0:
                # Empty cell: Red Button
                btn = InlineKeyboardButton(" ", callback_data=cell_id, style=ButtonStyle.DANGER)
            else:
                # Filled cell: Green Button with number
                btn = InlineKeyboardButton(f"{num}", callback_data=cell_id, style=ButtonStyle.SUCCESS)
            
            row_buttons.append(btn)
        keyboard.append(row_buttons)
    
    # 2. Add a single clean separator line
    keyboard.append([InlineKeyboardButton("───────────────", callback_data="sep_main")])
    
    # 3. Add Number Selection Buttons (1-9) in Blue
    number_row = [
        InlineKeyboardButton(f" {num} ", callback_data=f"n{num}", style=ButtonStyle.PRIMARY) 
        for num in range(1, 10)
    ]
    keyboard.append(number_row)
    
    # 4. Add Control Buttons (Hint & New Game)
    keyboard.append([
        InlineKeyboardButton("💡 Hint", callback_data="hint", style=ButtonStyle.SUCCESS),
        InlineKeyboardButton("🔄 New Game", callback_data="newgame", style=ButtonStyle.DANGER)
    ])
    
    return keyboard

async def send_game_image(message_or_query: Any, game: SudokuGame, is_callback: bool = False) -> None:
    """Sends or edits the message with the generated Sudoku image and keyboard."""
    img_bytes = game.image_gen.create_sudoku_image(puzzle=game.initial_puzzle, filled_cells=game.filled_cells)
    keyboard = create_button_grid(game)
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    # Short, concise caption as requested
    caption = (
        f"🎮 *Sudoku* ({game.difficulty.title()})\n"
        f"👤 Player: {game.starter_name}\n"
        f"💡 Hints: {MAX_HINTS - game.hints_used} | ❌ Errors: {game.errors}/{MAX_ERRORS}"
    )
    
    try:
        if is_callback:
            await message_or_query.edit_message_media(
                media=InputMediaPhoto(media=img_bytes, caption=caption, parse_mode=ParseMode.MARKDOWN),
                reply_markup=reply_markup
            )
        else:
            await message_or_query.reply_photo(
                photo=img_bytes, 
                caption=caption, 
                reply_markup=reply_markup, 
                parse_mode=ParseMode.MARKDOWN
            )
    except Exception as e:
        logger.error(f"Failed to send/edit image: {e}")

# ==============================================================================
# 6. BOT COMMAND HANDLERS
# ==============================================================================

@app.on_message(filters.command("start"))
async def start_cmd(client: Client, message: Message) -> None:
    """Handles the /start command."""
    welcome_text = (
        "🎮 *Axiom Sudoku Master*\n\n"
        "🧩 Welcome! Challenge your brain with unique puzzles.\n\n"
        "*Commands:*\n"
        "/new - Start medium game\n"
        "/easy, /medium, /hard, /expert - Choose difficulty\n"
        "/hint - Get a hint (Limited)\n"
        "/solve - Give up and see solution"
    )
    await message.reply_text(welcome_text, parse_mode=ParseMode.MARKDOWN)


@app.on_message(filters.command(["new", "easy", "medium", "hard", "expert"]))
async def new_game_cmd(client: Client, message: Message) -> None:
    """Handles game initialization commands."""
    cmd = message.command[0].lower()
    difficulty = 'medium' if cmd == 'new' else cmd
    
    user_id = message.from_user.id
    starter_name = message.from_user.mention
    
    # Initialize new game instance
    game = SudokuGame(user_id, user_id, starter_name, difficulty)
    game.generate_puzzle()
    
    # Store in memory
    user_games[user_id] = {'game': game, 'starter_id': user_id}
    
    # Persist to Redis if available
    if redis_client:
        try:
            redis_data = {
                'starter_id': user_id, 
                'starter_name': starter_name,
                'puzzle': game.puzzle, 
                'solution': game.solution,
                'difficulty': difficulty, 
                'hints': game.hints_used,
                'errors': game.errors, 
                'filled_cells': {f"{k[0]},{k[1]}": v for k, v in game.filled_cells.items()}
            }
            redis_client.setex(f"game:{user_id}", 3600, json.dumps(redis_data))
        except Exception as e:
            logger.error(f"Redis save error for user {user_id}: {e}")
    
    await send_game_image(message, game, is_callback=False)


@app.on_message(filters.command("hint"))
async def hint_cmd(client: Client, message: Message) -> None:
    """Handles the /hint command."""
    user_id = message.from_user.id
    if user_id not in user_games:
        return await message.reply_text("❌ No active game found. Use /new to start.")
    
    if user_games[user_id]['starter_id'] != user_id:
        return await message.reply_text("⛔ You can only use hints in your own game.")
    
    game = user_games[user_id]['game']
    if game.hints_used >= MAX_HINTS:
        return await message.reply_text("⛔ You have used all your hints!")
    
    _, msg = game.get_hint()
    await message.reply_text(msg)
    await send_game_image(message, game, is_callback=False)


@app.on_message(filters.command("solve"))
async def solve_cmd(client: Client, message: Message) -> None:
    """Handles the /solve command to reveal the entire board."""
    user_id = message.from_user.id
    if user_id not in user_games:
        return await message.reply_text("❌ No active game found.")
    
    game = user_games[user_id]['game']
    
    # Fill all remaining cells with the solution
    for i in range(9):
        for j in range(9):
            game.filled_cells[(i, j)] = game.solution[i][j]
            game.puzzle[i][j] = game.solution[i][j]
            
    await message.reply_text("📋 *SOLUTION REVEALED*", parse_mode=ParseMode.MARKDOWN)
    await send_game_image(message, game, is_callback=False)

# sudoku_bot.py mein kahin bhi ye add kar temporary test ke liye:
@app.on_message(filters.command("testgrid"))
async def test_grid(client: Client, message: Message):
    keyboard = []
    for i in range(9):
        row = []
        for j in range(9):
            row.append(InlineKeyboardButton(f"{i}{j}", callback_data=f"test{i}{j}"))
        keyboard.append(row)
        print(f"Row {i}: {len(row)} buttons")  # Debug print
    
    print(f"Total rows: {len(keyboard)}")
    await message.reply_text("Test grid sent. Check logs.", reply_markup=InlineKeyboardMarkup(keyboard))
    
# ==============================================================================
# 7. CALLBACK QUERY HANDLER (BUTTON INTERACTIONS)
# ==============================================================================

@app.on_callback_query(filters.regex(r"^(c\d{2}|n\d|hint|newgame|sep)"))
async def button_callback(client: Client, query: CallbackQuery) -> None:
    """Handles all inline button clicks with strict access control."""
    user_id = query.from_user.id
    
    # 1. Check if user has an active game
    if user_id not in user_games:
        return await query.answer("❌ No active game! Use /new to start.", show_alert=True)
    
    game_data = user_games[user_id]
    
    # 2. STRICT ACCESS CONTROL: Only the game starter can interact
    if game_data['starter_id'] != user_id:
        return await query.answer("⛔ This is not your game! Ask the host to let you play or start your own with /new.", show_alert=True)
    
    game = game_data['game']
    data = query.data
    
    # Handle Cell Selection
    if data.startswith("c") and len(data) == 3:
        row, col = int(data[1]), int(data[2])
        
        # Prevent selecting pre-filled cells
        if game.initial_puzzle[row][col] != 0:
            return await query.answer("🔒 This is a fixed cell, you cannot change it!", show_alert=True)
        
        game.selected_cell = (row, col)
        await query.answer(f"✅ Selected Row {row+1}, Col {col+1}\nNow tap a number below!")
        
    # Handle Number Input
    elif data.startswith("n"):
        if game.selected_cell is None:
            return await query.answer("⚠️ First tap a 🔴 (empty) cell on the grid!", show_alert=True)
        
        num = int(data[1])
        row, col = game.selected_cell
        
        success, msg = game.fill_cell(row, col, num)
        
        if success:
            await query.answer(msg)
            game.selected_cell = None  # Reset selection after successful fill
            
            # Check for win condition
            if game.completed:
                score = game.calculate_score()
                win_msg = (
                    f"🏆 *CONGRATULATIONS!*\n\n"
                    f"✅ Puzzle Solved!\n"
                    f"📊 Difficulty: {game.difficulty.title()}\n"
                    f"💡 Hints used: {game.hints_used}\n"
                    f"❌ Errors: {game.errors}\n"
                    f"⭐ Final Score: {score}\n\n"
                    f"Use /new to play again."
                )
                await query.message.reply_text(win_msg, parse_mode=ParseMode.MARKDOWN)
            
            # Refresh the board
            await send_game_image(query.message, game, is_callback=True)
        else:
            await query.answer(f"❌ {msg}", show_alert=True)
            
    # Handle Hint Button
    elif data == "hint":
        if game.hints_used >= MAX_HINTS:
            return await query.answer("⛔ No hints remaining!", show_alert=True)
        _, msg = game.get_hint()
        await query.answer(msg)
        await send_game_image(query.message, game, is_callback=True)
        
    # Handle New Game Button
    elif data == "newgame":
        await query.answer("ℹ️ Please use /new, /easy, /hard, or /expert to start a fresh game.", show_alert=True)
        
    # Handle Separator clicks (ignore)
    elif data.startswith("sep"):
        await query.answer()

# ==============================================================================
# 8. MAIN EXECUTION BLOCK
# ==============================================================================

if __name__ == "__main__":
    logger.info("🚀 Initializing Axiom Sudoku Bot...")
    logger.info(f"📦 Redis Status: {'Connected' if redis_client else 'In-Memory Fallback'}")
    
    try:
        app.run()
    except KeyboardInterrupt:
        logger.info("🛑 Bot stopped by user.")
    except Exception as e:
        logger.critical(f"💥 Fatal error occurred: {e}")
        sys.exit(1)
