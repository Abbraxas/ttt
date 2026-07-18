#!/usr/bin/env python3
"""
Sudoku Telegram Bot - Image Based
Production-ready with beautiful UI
"""

import os
import sys
import json
import random
import logging
import copy
from datetime import datetime
from typing import Dict, Optional, Tuple
from pyrogram.enums import ButtonStyle

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
)
from telegram.constants import ParseMode
from PIL import Image, ImageDraw, ImageFont
import io
import redis

from config import Config

# Configure logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)


class SudokuImageGenerator:
    """Generate beautiful Sudoku puzzle images"""
    
    def __init__(self):
        self.cell_size = 45
        self.grid_size = 9
        self.border = 3
        self.thick_border = 4
        
    def create_sudoku_image(self, puzzle: list, filled_cells: dict = None) -> io.BytesIO:
        """
        Create beautiful Sudoku image with colored cells
        
        Args:
            puzzle: 9x9 grid (0 for empty)
            filled_cells: dict of {(row, col): number} for user-filled cells
        """
        if filled_cells is None:
            filled_cells = {}
        
        # Calculate image size
        width = self.cell_size * self.grid_size + self.border * 2
        height = self.cell_size * self.grid_size + self.border * 2 + 100  # Extra for header/footer
        
        # Create image with dark background (like Word Grid)
        img = Image.new('RGB', (width, height), color='#0e1a23')
        draw = ImageDraw.Draw(img)
        
        # Load fonts
        try:
            font_large = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 24)
            font_small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 12)
        except:
            font_large = ImageFont.load_default()
            font_small = ImageFont.load_default()
        
        # Draw header
        draw.text((width // 2 - 50, 15), "SUDOKU", fill='#00d9ff', font=font_large)
        
        # Draw grid starting position
        grid_start_x = self.border
        grid_start_y = self.border + 80
        
        # Draw cells
        for i in range(self.grid_size):
            for j in range(self.grid_size):
                x1 = grid_start_x + j * self.cell_size
                y1 = grid_start_y + i * self.cell_size
                x2 = x1 + self.cell_size
                y2 = y1 + self.cell_size
                
                # Get number for this cell
                num = puzzle[i][j]
                if (i, j) in filled_cells:
                    num = filled_cells[(i, j)]
                
                # Determine cell color
                if num != 0:
                    # Filled cell - GREEN
                    cell_color = '#00cc66'
                    text_color = '#ffffff'
                else:
                    # Empty cell - RED/DARK
                    cell_color = '#cc3333' if (i + j) % 2 == 0 else '#992222'
                    text_color = '#ffffff'
                
                # Draw cell with rounded corners effect
                draw.rectangle([x1 + 1, y1 + 1, x2 - 1, y2 - 1], fill=cell_color)
                
                # Draw number
                if num != 0:
                    text = str(num)
                    # Calculate text position (centered)
                    bbox = draw.textbbox((0, 0), text, font=font_large)
                    text_width = bbox[2] - bbox[0]
                    text_height = bbox[3] - bbox[1]
                    text_x = x1 + (self.cell_size - text_width) // 2
                    text_y = y1 + (self.cell_size - text_height) // 2
                    draw.text((text_x, text_y), text, fill=text_color, font=font_large)
        
        # Draw thick borders for 3x3 boxes
        for i in range(4):
            pos = i * 3 * self.cell_size
            
            # Vertical thick lines
            draw.line([
                (grid_start_x + pos, grid_start_y),
                (grid_start_x + pos, grid_start_y + 9 * self.cell_size)
            ], fill='#ffffff', width=self.thick_border)
            
            # Horizontal thick lines
            draw.line([
                (grid_start_x, grid_start_y + pos),
                (grid_start_x + 9 * self.cell_size, grid_start_y + pos)
            ], fill='#ffffff', width=self.thick_border)
        
        # Draw outer border
        draw.rectangle([
            grid_start_x, grid_start_y,
            grid_start_x + 9 * self.cell_size,
            grid_start_y + 9 * self.cell_size
        ], outline='#ffffff', width=2)
        
        # Save to bytes
        img_bytes = io.BytesIO()
        img.save(img_bytes, format='PNG')
        img_bytes.seek(0)
        
        return img_bytes
    
    def create_button_grid(self, puzzle: list, filled_cells: dict = None) -> list:
        """
        Create inline keyboard buttons for Telegram
        
        Returns: List of lists of InlineKeyboardButton
        """
        if filled_cells is None:
            filled_cells = {}
        
        keyboard = []
        
        # Create 9x9 grid buttons
        for i in range(self.grid_size):
            row_buttons = []
            for j in range(self.grid_size):
                num = puzzle[i][j]
                if (i, j) in filled_cells:
                    num = filled_cells[(i, j)]
                
                cell_id = f"c{i}{j}"
                
                if num == 0:
                    # Empty cell - RED circle
                    btn = InlineKeyboardButton("🔴", callback_data=cell_id, style=ButtonStyle.DANGER)
                else:
                    # Filled cell - GREEN with number
                    btn = InlineKeyboardButton(f"✅{num}", callback_data=cell_id, style=ButtonStyle.SUCCESS)
                
                row_buttons.append(btn)
            
            keyboard.append(row_buttons)
            
            # Add separator every 3 rows
            if (i + 1) % 3 == 0 and i < 8:
                keyboard.append([
                    InlineKeyboardButton("━━━━━━┼━━━", callback_data=f"sep{i}")
                ])
        
        # Add number selection buttons (1-9)
        keyboard.append([InlineKeyboardButton("──────", callback_data="sep_num")])
        
        number_row = []
        for num in range(1, 10):
            number_row.append(
                InlineKeyboardButton(f" {num} ", callback_data=f"n{num}")
            )
        keyboard.append(number_row)
        
        # Add control buttons
        keyboard.append([
            InlineKeyboardButton("💡 Hint", callback_data="hint"),
            InlineKeyboardButton("🔄 New Game", callback_data="newgame")
        ])
        
        return keyboard


class SudokuGame:
    """Sudoku Game Class"""
    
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
        self.filled_cells = {}  # Track user-filled cells
        self.image_gen = SudokuImageGenerator()
    
    def generate_puzzle(self) -> bool:
        """Generate Sudoku puzzle programmatically (No OpenAI needed)"""
        # Generate complete solved grid
        self.solution = self._generate_complete_grid()
        
        # Create puzzle by removing numbers
        self.puzzle = [row[:] for row in self.solution]
        
        # Difficulty-based holes to create
        holes = {
            'easy': 35,
            'medium': 45,
            'hard': 55,
            'expert': 64
        }.get(self.difficulty, 45)
        
        # Remove numbers randomly
        positions = [(i, j) for i in range(9) for j in range(9)]
        random.shuffle(positions)
        
        for i, j in positions[:holes]:
            self.puzzle[i][j] = 0
        
        self.initial_puzzle = [row[:] for row in self.puzzle]
        
        logger.info(f"Generated {self.difficulty} puzzle programmatically")
        return True
    
    def _generate_complete_grid(self) -> list:
        """Generate a complete valid Sudoku grid"""
        # Base pattern
        base = [
            [1, 2, 3, 4, 5, 6, 7, 8, 9],
            [4, 5, 6, 7, 8, 9, 1, 2, 3],
            [7, 8, 9, 1, 2, 3, 4, 5, 6],
            [2, 3, 1, 5, 6, 4, 8, 9, 7],
            [5, 6, 4, 8, 9, 7, 2, 3, 1],
            [8, 9, 7, 2, 3, 1, 5, 6, 4],
            [3, 1, 2, 6, 4, 5, 9, 7, 8],
            [6, 4, 5, 9, 7, 8, 3, 1, 2],
            [9, 7, 8, 3, 1, 2, 6, 4, 5]
        ]
        
        # Shuffle rows within bands
        grid = [row[:] for row in base]
        
        # Random swaps
        for _ in range(10):
            # Swap two rows in same band
            band = random.randint(0, 2)
            row1 = band * 3 + random.randint(0, 2)
            row2 = band * 3 + random.randint(0, 2)
            grid[row1], grid[row2] = grid[row2], grid[row1]
            
            # Swap two columns in same stack
            stack = random.randint(0, 2)
            col1 = stack * 3 + random.randint(0, 2)
            col2 = stack * 3 + random.randint(0, 2)
            for i in range(9):
                grid[i][col1], grid[i][col2] = grid[i][col2], grid[i][col1]
        
        # Shuffle numbers (1-9 mapping)
        nums = list(range(1, 10))
        random.shuffle(nums)
        for i in range(9):
            for j in range(9):
                grid[i][j] = nums[grid[i][j] - 1]
        
        return grid
    
    def fill_cell(self, row: int, col: int, num: int) -> Tuple[bool, str]:
        """Fill a cell with number"""
        if self.puzzle[row][col] != 0:
            return False, "Cell already filled!"
        
        if self.solution[row][col] != num:
            self.errors += 1
            return False, f" Wrong! Try again."
        
        self.puzzle[row][col] = num
        self.filled_cells[(row, col)] = num
        
        if self.is_complete():
            self.completed = True
            return True, "🎉 PUZZLE COMPLETED!"
        
        return True, f"✅ Correct!"
    
    def is_complete(self) -> bool:
        """Check if puzzle is solved"""
        for i in range(9):
            for j in range(9):
                if self.puzzle[i][j] != self.solution[i][j]:
                    return False
        return True
    
    def get_hint(self) -> Tuple[Optional[Tuple], str]:
        """Get a hint"""
        empty_cells = [
            (i, j) for i in range(9) for j in range(9)
            if self.puzzle[i][j] == 0
        ]
        
        if not empty_cells:
            return None, "No empty cells!"
        
        row, col = random.choice(empty_cells)
        correct_num = self.solution[row][col]
        self.puzzle[row][col] = correct_num
        self.filled_cells[(row, col)] = correct_num
        self.hints_used += 1
        
        return (row, col, correct_num), f"💡 Hint: ({row+1},{col+1}) = {correct_num}"
    
    def calculate_score(self) -> int:
        """Calculate final score"""
        base_score = 1000
        hint_penalty = self.hints_used * 50
        error_penalty = self.errors * 20
        
        difficulty_multiplier = {
            'easy': 1,
            'medium': 2,
            'hard': 3,
            'expert': 4
        }
        
        score = (base_score - hint_penalty - error_penalty) * difficulty_multiplier.get(self.difficulty, 1)
        return max(0, score)


# Initialize Redis (optional)
try:
    redis_client = redis.from_url(Config.REDIS_URL)
    redis_client.ping()
    logger.info("✅ Connected to Redis")
except:
    redis_client = None
    logger.warning("⚠️ Redis not available, using in-memory storage")

# Game storage
user_games: Dict[int, SudokuGame] = {}


# Bot Command Handlers
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Send welcome message"""
    welcome_text = (
        "🎮 *SUDOKU MASTER BOT*\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "🧩 *Welcome to the ultimate Sudoku experience!*\n\n"
        "*🎯 How to Play:*\n"
        "1️ Start a game with /new\n"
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
        "/help - Show this message\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        " *Ready to challenge your brain?*"
    )
    
    await update.message.reply_text(welcome_text, parse_mode=ParseMode.MARKDOWN)


async def new_game(update: Update, context: ContextTypes.DEFAULT_TYPE, difficulty: str = 'medium') -> None:
    """Start a new game"""
    user_id = update.effective_user.id
    
    # Create new game
    game = SudokuGame(user_id, difficulty)
    game.generate_puzzle()
    user_games[user_id] = game
    
    # Save to Redis if available
    if redis_client:
        try:
            redis_client.setex(
                f"game:{user_id}",
                3600,
                json.dumps({
                    'puzzle': game.puzzle,
                    'solution': game.solution,
                    'initial': game.initial_puzzle,
                    'difficulty': difficulty,
                    'hints': game.hints_used,
                    'errors': game.errors,
                    'filled_cells': {f"{k[0]},{k[1]}": v for k, v in game.filled_cells.items()}
                })
            )
        except Exception as e:
            logger.error(f"Redis save error: {e}")
    
    # Send game image with buttons
    await send_game_image(update, context, game)


async def start_easy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await new_game(update, context, 'easy')

async def start_medium(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await new_game(update, context, 'medium')

async def start_hard(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await new_game(update, context, 'hard')

async def start_expert(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await new_game(update, context, 'expert')


async def send_game_image(update: Update, context: ContextTypes.DEFAULT_TYPE, game: SudokuGame):
    """Send Sudoku as beautiful image with styled buttons"""
    
    # Generate image
    img_bytes = game.image_gen.create_sudoku_image(
        puzzle=game.initial_puzzle,
        filled_cells=game.filled_cells
    )
    
    # Create button grid
    keyboard = game.image_gen.create_button_grid(
        puzzle=game.initial_puzzle,
        filled_cells=game.filled_cells
    )
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    # Comprehensive caption with instructions
    difficulty_emoji = {
        'easy': '🟢',
        'medium': '🟡',
        'hard': '',
        'expert': '🔴'
    }.get(game.difficulty, '🟡')
    
    caption = (
        f"{difficulty_emoji} *SUDOKU - {game.difficulty.title()}*\n"
        f"━━━━━━━━━━━━━━━━\n\n"
        f" *Hints Left:* {Config.MAX_HINTS - game.hints_used}\n"
        f"❌ *Errors:* {game.errors}/{Config.MAX_ERRORS}\n\n"
        f"🎮 *How to Play:*\n"
        f"1. Tap 🔴 to select empty cell\n"
        f"2. Tap number (1-9) to fill\n"
        f"3. ✅ Green = Filled correctly\n\n"
        f"💡 Use /hint if stuck!\n"
        f" Use /new for new game"
    )
    
    # Send image
    try:
        if hasattr(update, 'callback_query') and update.callback_query:
            await update.callback_query.edit_message_media(
                media={
                    'type': 'photo',
                    'media': 'attach://sudoku.png',
                    'caption': caption,
                    'parse_mode': 'Markdown'
                },
                reply_markup=reply_markup
            )
        else:
            await update.message.reply_photo(
                photo=img_bytes,
                caption=caption,
                reply_markup=reply_markup,
                parse_mode=ParseMode.MARKDOWN
            )
    except Exception as e:
        logger.error(f"Error sending image: {e}")
        # Fallback to text
        await update.message.reply_text(" Game loaded! Use buttons to play.")


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle inline button clicks"""
    query = update.callback_query
    await query.answer()
    
    user_id = update.effective_user.id
    
    if user_id not in user_games:
        await query.answer(" No active game! Use /new")
        return
    
    game = user_games[user_id]
    data = query.data
    
    if data.startswith("c") and len(data) == 3:
        # Cell selected
        row = int(data[1])
        col = int(data[2])
        
        if game.initial_puzzle[row][col] != 0:
            await query.answer("🔒 This cell is fixed!", show_alert=True)
            return
        
        game.selected_cell = (row, col)
        await query.answer(f" Selected: Row {row+1}, Col {col+1}\nNow tap a number!")
        
        # Refresh to show selection (optional visual feedback)
        # For now, just acknowledge
        
    elif data.startswith("n"):
        # Number selected
        if game.selected_cell is None:
            await query.answer("⚠️ First select a  cell!", show_alert=True)
            return
        
        num = int(data[1])
        row, col = game.selected_cell
        
        success, msg = game.fill_cell(row, col, num)
        
        if success:
            await query.answer(msg)
            game.selected_cell = None
            
            if game.completed:
                score = game.calculate_score()
                await query.message.reply_text(
                    f" *CONGRATULATIONS!*\n\n"
                    f"✅ *Puzzle Solved!*\n"
                    f"📊 Difficulty: {game.difficulty.title()}\n"
                    f"💡 Hints used: {game.hints_used}\n"
                    f"❌ Errors: {game.errors}\n"
                    f"⭐ Score: {score}\n\n"
                    f"Play again: /new",
                    parse_mode=ParseMode.MARKDOWN
                )
            
            await send_game_image(update, context, game)
        else:
            await query.answer(msg, show_alert=True)
    
    elif data == "hint":
        if game.hints_used >= Config.MAX_HINTS:
            await query.answer("⛔ No hints left!", show_alert=True)
            return
        
        hint_data, msg = game.get_hint()
        await query.answer(msg)
        await send_game_image(update, context, game)
    
    elif data == "newgame":
        await query.message.reply_text(" Starting new game... Use /new or /easy /medium /hard /expert")
    
    elif data.startswith("sep"):
        await query.answer()


async def hint_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Provide hint"""
    user_id = update.effective_user.id
    
    if user_id not in user_games:
        await update.message.reply_text("❌ No active game!")
        return
    
    game = user_games[user_id]
    
    if game.hints_used >= Config.MAX_HINTS:
        await update.message.reply_text("⛔ No hints remaining!")
        return
    
    _, msg = game.get_hint()
    await update.message.reply_text(f"{msg}")
    await send_game_image(update, context, game)


async def solve_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show solution"""
    user_id = update.effective_user.id
    
    if user_id not in user_games:
        await update.message.reply_text("❌ No active game!")
        return
    
    game = user_games[user_id]
    
    # Fill all cells with solution
    for i in range(9):
        for j in range(9):
            game.filled_cells[(i, j)] = game.solution[i][j]
    
    await update.message.reply_text("📋 *SOLUTION:* All cells filled!")
    await send_game_image(update, context, game)


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show user statistics"""
    user_id = update.effective_user.id
    
    if redis_client:
        try:
            stats = redis_client.hgetall(f"stats:{user_id}")
            if stats:
                stats_text = (
                    f"📊 *Your Statistics*\n\n"
                    f" Games Played: {stats.get(b'played', b'0').decode()}\n"
                    f"🏆 Games Won: {stats.get(b'won', b'0').decode()}\n"
                    f"💡 Total Hints: {stats.get(b'hints', b'0').decode()}\n"
                    f"⭐ Best Score: {stats.get(b'best', b'0').decode()}"
                )
                await update.message.reply_text(stats_text, parse_mode=ParseMode.MARKDOWN)
                return
        except:
            pass
    
    await update.message.reply_text("📊 No statistics available yet!")


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show help"""
    await start(update, context)


def main() -> None:
    """Main function"""
    # Validate config
    try:
        Config.validate()
    except ValueError as e:
        logger.error(f"Configuration error: {e}")
        sys.exit(1)
    
    # Create application
    application = Application.builder().token(Config.TELEGRAM_BOT_TOKEN).build()
    
    # Add handlers
    application.add_handler(CommandHandler('start', start))
    application.add_handler(CommandHandler('new', lambda u, c: new_game(u, c, 'medium')))
    application.add_handler(CommandHandler('easy', start_easy))
    application.add_handler(CommandHandler('medium', start_medium))
    application.add_handler(CommandHandler('hard', start_hard))
    application.add_handler(CommandHandler('expert', start_expert))
    application.add_handler(CommandHandler('hint', hint_command))
    application.add_handler(CommandHandler('solve', solve_command))
    application.add_handler(CommandHandler('stats', stats_command))
    application.add_handler(CommandHandler('help', help_command))
    application.add_handler(CallbackQueryHandler(button_handler))
    
    logger.info("🤖 Sudoku Bot starting...")
    
    # Run bot
    if Config.ENVIRONMENT == 'production':
        # Production webhook mode (for Heroku/Railway)
        application.run_webhook(
            listen='0.0.0.0',
            port=Config.PORT,
            webhook_url=None
        )
    else:
        # Local polling mode
        application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    main()
