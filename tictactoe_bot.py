import os
import random
import logging
from typing import Dict, Optional
from pyrogram import Client, filters
from pyrogram.types import Message, InlineKeyboardButton, InlineKeyboardMarkup, CallbackQuery
from pyrogram.enums import ButtonStyle, ParseMode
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

app = Client("tictactoe_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)

# Game Storage: game_id -> game_data
# game_id = f"{chat_id}:{msg_id}"
games: Dict[str, dict] = {}
player_games: Dict[int, str] = {}  # user_id -> game_id (for tracking)

class TicTacToeGame:
    def __init__(self, chat_id: int, msg_id: int, player1_id: int, player1_name: str):
        self.chat_id = chat_id
        self.msg_id = msg_id
        self.board = [''] * 9  # 9 empty cells
        self.player1 = {'id': player1_id, 'name': player1_name, 'symbol': 'X'}
        self.player2 = {'id': None, 'name': None, 'symbol': 'O'}
        self.current_turn = 'X'  # X always starts
        self.winner = None
        self.game_over = False
        self.moves_count = 0
    
    def is_valid_move(self, pos: int) -> bool:
        return 0 <= pos < 9 and self.board[pos] == ''
    
    def make_move(self, pos: int, symbol: str) -> bool:
        if not self.is_valid_move(pos):
            return False
        
        self.board[pos] = symbol
        self.moves_count += 1
        
        # Check winner
        if self.check_winner(symbol):
            self.winner = symbol
            self.game_over = True
        elif self.moves_count == 9:
            self.game_over = True  # Draw
        
        # Switch turn
        self.current_turn = 'O' if symbol == 'X' else 'X'
        return True
    
    def check_winner(self, symbol: str) -> bool:
        # Winning combinations
        wins = [
            [0, 1, 2], [3, 4, 5], [6, 7, 8],  # Rows
            [0, 3, 6], [1, 4, 7], [2, 5, 8],  # Columns
            [0, 4, 8], [2, 4, 6]  # Diagonals
        ]
        return any(all(self.board[pos] == symbol for pos in line) for line in wins)
    
    def get_current_player(self) -> dict:
        return self.player1 if self.current_turn == 'X' else self.player2

def create_game_keyboard(game: TicTacToeGame, selected_pos: Optional[int] = None) -> InlineKeyboardMarkup:
    """Create 3x3 grid with all GREEN buttons, RED for selected"""
    keyboard = []
    
    for row in range(3):
        buttons = []
        for col in range(3):
            pos = row * 3 + col
            cell_value = game.board[pos]
            
            # Button text: X, O, or empty
            if cell_value == 'X':
                text = "❌"
            elif cell_value == 'O':
                text = ""
            else:
                text = "·"  # Empty dot
            
            # Style: RED if selected, GREEN otherwise
            if pos == selected_pos:
                style = ButtonStyle.DANGER  # Red
            else:
                style = ButtonStyle.SUCCESS  # Green
            
            btn = InlineKeyboardButton(
                text=text,
                callback_data=f"move_{pos}",
                style=style
            )
            buttons.append(btn)
        keyboard.append(buttons)
    
    # Add status and controls
    if game.game_over:
        if game.winner:
            winner_name = game.player1['name'] if game.winner == 'X' else game.player2['name']
            status_text = f"🏆 {winner_name} Wins!"
        else:
            status_text = " Draw!"
    else:
        current = game.get_current_player()
        if current['name']:
            status_text = f"⏳ {current['name']}'s Turn ({'❌' if current['symbol'] == 'X' else '⭕'})"
        else:
            status_text = "⏳ Waiting for Player 2..."
    
    keyboard.append([InlineKeyboardButton(status_text, callback_data="status")])
    
    if not game.game_over and game.player2['id']:
        keyboard.append([InlineKeyboardButton("🔄 New Game", callback_data="new_game", style=ButtonStyle.PRIMARY)])
    
    return InlineKeyboardMarkup(keyboard)

def get_game_caption(game: TicTacToeGame) -> str:
    """Generate game caption with player info"""
    p1_mention = f"<a href='tg://user?id={game.player1['id']}'>{game.player1['name']}</a>"
    
    if game.player2['name']:
        p2_mention = f"<a href='tg://user?id={game.player2['id']}'>{game.player2['name']}</a>"
    else:
        p2_mention = "Waiting..."
    
    caption = (
        f"❌ **Player 1:** {p1_mention}\n"
        f"⭕ **Player 2:** {p2_mention}\n\n"
    )
    
    if game.game_over:
        if game.winner:
            winner = game.player1['name'] if game.winner == 'X' else game.player2['name']
            caption += f"🏆 **{winner} WINS!** 🎉\n\n"
        else:
            caption += "🤝 **Game Draw!**\n\n"
        caption += "/newttt - Play Again"
    else:
        current = game.get_current_player()
        if current['name']:
            caption += f"️ **{current['name']}'s Turn**\nTap a cell to play!"
        else:
            caption += "👆 **Tap /join to play!**"
    
    return caption

@app.on_message(filters.command("start"))
async def start_cmd(client: Client, message: Message):
    text = (
        " **Tic-Tac-Toe Bot** ⭕\n\n"
        "**Commands:**\n"
        "/newttt - Create new game\n"
        "/join - Join as Player 2\n"
        "/mygame - Check your active game\n\n"
        "**How to Play:**\n"
        "1. Create game with /newttt\n"
        "2. Friend joins with /join\n"
        "3. Tap green button to select\n"
        "4. Tap again to place your mark\n"
        "5. First to get 3 in a row wins!"
    )
    await message.reply_text(text, parse_mode=ParseMode.MARKDOWN)

@app.on_message(filters.command("newttt"))
async def new_game_cmd(client: Client, message: Message):
    """Create new Tic-Tac-Toe game"""
    chat_id = message.chat.id
    msg_id = message.id
    
    game_id = f"{chat_id}:{message.id}"
    player1_name = message.from_user.first_name
    
    game = TicTacToeGame(chat_id, msg_id, message.from_user.id, player1_name)
    games[game_id] = game
    player_games[message.from_user.id] = game_id
    
    keyboard = create_game_keyboard(game)
    caption = get_game_caption(game)
    
    await message.reply_text(
        caption,
        reply_markup=keyboard,
        parse_mode=ParseMode.HTML
    )
    
    await message.delete()  # Delete command message

@app.on_message(filters.command("join"))
async def join_game_cmd(client: Client, message: Message):
    """Join existing game as Player 2"""
    chat_id = message.chat.id
    
    # Find active game for this user
    user_game_id = player_games.get(message.from_user.id)
    if user_game_id and user_game_id in games:
        return await message.reply("⛔ You already have an active game!", delete_after=5)
    
    # Find game where player2 is None
    target_game = None
    target_game_id = None
    
    for gid, game in games.items():
        if game.chat_id == chat_id and game.player2['id'] is None and not game.game_over:
            target_game = game
            target_game_id = gid
            break
    
    if not target_game:
        return await message.reply("❌ No active game to join! Use /newttt to create one.", delete_after=5)
    
    # Join the game
    target_game.player2['id'] = message.from_user.id
    target_game.player2['name'] = message.from_user.first_name
    player_games[message.from_user.id] = target_game_id
    
    await message.reply("✅ Joined as Player 2 (⭕)! Game started.", delete_after=5)
    
    # Update game message
    keyboard = create_game_keyboard(target_game)
    caption = get_game_caption(target_game)
    
    try:
        await app.edit_message_text(
            chat_id=target_game.chat_id,
            message_id=target_game.msg_id,
            text=caption,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML
        )
    except Exception as e:
        logger.error(f"Update error: {e}")

@app.on_callback_query(filters.regex(r"^move_(\d+)$"))
async def move_callback(client: Client, query: CallbackQuery):
    """Handle cell selection and move"""
    game_id = None
    for gid, game in games.items():
        if game.chat_id == query.message.chat.id and game.msg_id == query.message.id:
            game_id = gid
            break
    
    if not game_id or game_id not in games:
        return await query.answer("Game not found!", show_alert=True)
    
    game = games[game_id]
    pos = int(query.data.split("_")[1])
    
    # Check if game is over
    if game.game_over:
        return await query.answer("Game is over!", show_alert=True)
    
    # Check if player2 joined
    if not game.player2['id']:
        return await query.answer("Wait for player 2 to join with /join", show_alert=True)
    
    # Check if it's user's turn
    if query.from_user.id != game.get_current_player()['id']:
        current_player = game.get_current_player()['name']
        return await query.answer(f"⏳ {current_player}'s turn!", show_alert=True)
    
    # Check if valid move
    if not game.is_valid_move(pos):
        return await query.answer("❌ Cell already filled!", show_alert=True)
    
    # Make the move
    symbol = game.current_turn
    game.make_move(pos, symbol)
    
    # Update game
    keyboard = create_game_keyboard(game)
    caption = get_game_caption(game)
    
    try:
        await query.message.edit_text(
            text=caption,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML
        )
        await query.answer("✅ Move made!" if not game.game_over else "Game over!", show_alert=False)
    except Exception as e:
        logger.error(f"Edit error: {e}")
        await query.answer("Move successful!", show_alert=False)

@app.on_callback_query(filters.regex("^(new_game|status)$"))
async def other_callbacks(client: Client, query: CallbackQuery):
    """Handle status and new game buttons"""
    if query.data == "new_game":
        # Find game
        game_id = None
        for gid, game in games.items():
            if game.chat_id == query.message.chat.id and game.msg_id == query.message.id:
                game_id = gid
                break
        
        if game_id:
            # Create new game with same players
            old_game = games[game_id]
            new_game = TicTacToeGame(
                old_game.chat_id,
                old_game.msg_id,
                old_game.player2['id'],  # Swap players
                old_game.player2['name']
            )
            new_game.player2['id'] = old_game.player1['id']
            new_game.player2['name'] = old_game.player1['name']
            
            games[game_id] = new_game
            
            keyboard = create_game_keyboard(new_game)
            caption = get_game_caption(new_game)
            
            await query.message.edit_text(
                text=caption,
                reply_markup=keyboard,
                parse_mode=ParseMode.HTML
            )
            await query.answer("🔄 New game started!", show_alert=False)
    else:
        await query.answer()

@app.on_message(filters.command("mygame"))
async def my_game_cmd(client: Client, message: Message):
    """Show user's active game"""
    user_id = message.from_user.id
    game_id = player_games.get(user_id)
    
    if not game_id or game_id not in games:
        return await message.reply("❌ No active game! Use /newttt to start.", delete_after=5)
    
    game = games[game_id]
    caption = get_game_caption(game)
    
    await message.reply(caption, parse_mode=ParseMode.HTML, delete_after=10)

if __name__ == "__main__":
    logger.info("⭕ Tic-Tac-Toe Bot Started")
    app.run()
