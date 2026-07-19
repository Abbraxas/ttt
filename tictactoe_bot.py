import os
import logging
import time
from typing import Dict, Optional, Tuple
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

# Game Storage
active_games: Dict[int, dict] = {}
player_sessions: Dict[int, int] = {}  # user_id -> chat_id

class TicTacToeGame:
    def __init__(self, chat_id: int, player1_id: int, player1_name: str, msg_id: Optional[int] = None):
        self.chat_id = chat_id
        self.msg_id = msg_id
        self.board = [''] * 9  # Empty cells
        self.player1 = {
            'id': player1_id,
            'name': player1_name,
            'symbol': 'X',
            'wins': 0
        }
        self.player2 = {
            'id': None,
            'name': None,
            'symbol': 'O',
            'wins': 0
        }
        self.current_turn = 'X'  # X always starts
        self.winner = None
        self.game_over = False
        self.moves_count = 0
        self.selected_cell = None  # For two-tap selection
        self.created_at = time.time()
    
    def is_valid_move(self, position: int) -> bool:
        """Check if move is valid"""
        return 0 <= position < 9 and self.board[position] == ''
    
    def make_move(self, position: int, symbol: str) -> Tuple[bool, str]:
        """Make a move and return (success, message)"""
        if not self.is_valid_move(position):
            return False, "𝐂‌єʟʟ ᴧʟꝛєᴧᴅʏ ғɪʟʟєᴅ!"
        
        self.board[position] = symbol
        self.moves_count += 1
        
        # Check for winner
        if self.check_winner(symbol):
            self.winner = symbol
            self.game_over = True
            winner_name = self.player1['name'] if symbol == 'X' else self.player2['name']
            if symbol == 'X':
                self.player1['wins'] += 1
            else:
                self.player2['wins'] += 1
            return True, f"{winner_name} 𝐖‌𝐈‌𝐍‌𝐒‌!"
        
        # Check for draw
        if self.moves_count == 9:
            self.game_over = True
            # IMPORTANT: Switch turn even on draw for fair play
            self.current_turn = 'O' if symbol == 'X' else 'X'
            return True, "𝐆‌ᴧϻє 𝐃‌ꝛᴧᴡ!"
        
        # Switch turn
        self.current_turn = 'O' if symbol == 'X' else 'X'
        self.selected_cell = None
        return True, "𝐌‌σᴠє sυᴄᴄєssғυʟ!"
    
    def check_winner(self, symbol: str) -> bool:
        """Check if the given symbol has won"""
        winning_combinations = [
            [0, 1, 2], [3, 4, 5], [6, 7, 8],  # Rows
            [0, 3, 6], [1, 4, 7], [2, 5, 8],  # Columns
            [0, 4, 8], [2, 4, 6]  # Diagonals
        ]
        return any(all(self.board[pos] == symbol for pos in combo) for combo in winning_combinations)
    
    def get_current_player(self) -> dict:
        """Get the current player's data"""
        return self.player1 if self.current_turn == 'X' else self.player2
    
    def get_opponent(self, user_id: int) -> Optional[dict]:
        """Get opponent player data"""
        if user_id == self.player1['id']:
            return self.player2
        elif user_id == self.player2['id']:
            return self.player1
        return None

def create_game_keyboard(game: TicTacToeGame) -> InlineKeyboardMarkup:
    """Create 3x3 grid keyboard with ALL GREEN buttons"""
    keyboard = []
    
    for row in range(3):
        buttons_row = []
        for col in range(3):
            position = row * 3 + col
            cell_value = game.board[position]
            
            if cell_value == 'X':
                button_text = "❌"
                button_style = ButtonStyle.DANGER  # Red for X
            elif cell_value == 'O':
                button_text = "⭕"
                button_style = ButtonStyle.PRIMARY  # Green for O
            else:
                button_text = " "
                button_style = ButtonStyle.SUCCESS  # Blue/Neutral for empty
            
            button = InlineKeyboardButton(
                text=button_text,
                callback_data=f"cell_{position}",
                style=button_style
            )
            buttons_row.append(button)
        keyboard.append(buttons_row)
    
    # Add status row
    if game.game_over:
        if game.winner:
            winner_name = game.player1['name'] if game.winner == 'X' else game.player2['name']
            status_text = f"{winner_name} 𝐖‌ɪηs!"
        else:
            status_text = "𝐆‌ᴧϻє 𝐃‌ꝛᴧᴡ!"
    else:
        current_player = game.get_current_player()
        if current_player['name']:
            symbol_emoji = "❌" if current_player['symbol'] == 'X' else ""
            status_text = f"{current_player['name']}'s 𝐓‌υꝛη {symbol_emoji}"
        else:
            status_text = "𝐖‌ᴧɪᴛɪηɢ ғσꝛ 𝐏‌ʟᴧʏєꝛ 𝟸 ᴛσ ᴊσɪη..."
    
    keyboard.append([InlineKeyboardButton(status_text, callback_data="status_info", style=ButtonStyle.DANGER)])
    
    # Add control buttons - FIXED: Show even when game is over
    if game.player2['id']:
        keyboard.append([
            InlineKeyboardButton("🔄 𝐍‌єᴡ 𝐆‌ᴧϻє", callback_data="new_game", style=ButtonStyle.PRIMARY),
            InlineKeyboardButton("📊 𝐒‌ᴛᴧᴛs", callback_data="view_stats", style=ButtonStyle.PRIMARY)
        ])
    
    return InlineKeyboardMarkup(keyboard)

def get_game_caption(game: TicTacToeGame) -> str:
    """Generate rich caption with player mentions using HTML tags"""
    # Create mentions
    player1_mention = f"<a href='tg://user?id={game.player1['id']}'>{game.player1['name']}</a>"
    
    if game.player2['name']:
        player2_mention = f"<a href='tg://user?id={game.player2['id']}'>{game.player2['name']}</a>"
    else:
        player2_mention = "𝐖‌ᴧɪᴛɪηɢ..."
    
    # Build caption with HTML bold tags
    caption = (
        f"❌ <b>𝐏‌ʟᴧʏєꝛ 1:</b> {player1_mention}\n"
        f"⭕ <b>𝐏‌ʟᴧʏєꝛ 2:</b> {player2_mention}\n\n"
    )
    
    if game.game_over:
        if game.winner:
            winner_name = game.player1['name'] if game.winner == 'X' else game.player2['name']
            caption += f"🏆 <b>{winner_name} 𝐖‌𝐈‌𝐍‌𝐒‌!</b>\n\n"
            caption += f"𝐏‌𝟷 𝐖‌ɪηs: {game.player1['wins']} | 𝐏‌2 𝐖‌ɪηs: {game.player2['wins']}"
        else:
            caption += "🤝 <b>𝐆‌ᴧϻє 𝐃‌ꝛᴧᴡ!</b>\n\n"
            caption += f"📊 𝐏‌𝟷 𝐖‌ɪηs: {game.player1['wins']} | 𝐏‌2 𝐖‌ɪηs: {game.player2['wins']}"
    else:
        current_player = game.get_current_player()
        if current_player['name']:
            caption += f"𝐓‌ᴧᴘ /join ᴛσ ᴊσɪη ᴛʜє ᴧs sєᴄσηᴅ ᴘʟᴧʏєꝛ.\n⏳ <b>{current_player['name']}'s 𝐓‌υꝛη</b>\n"
            caption += "𝐓‌ᴧᴘ ᴧ ɢꝛєєη ʙυᴛᴛση ᴛσ sєʟєᴄᴛ & ᴘʟᴧʏ!"
        else:
            caption += "<b>𝐓‌ʏᴘє /join ᴛσ ᴘʟᴧʏ</b>"
    
    return caption

async def send_game_message(chat_id: int, game: TicTacToeGame, text: str = None):
    """Send or update game message"""
    caption = get_game_caption(game)
    keyboard = create_game_keyboard(game)
    
    try:
        if game.msg_id:
            # Try to edit existing message
            await app.edit_message_text(
                chat_id=chat_id,
                message_id=game.msg_id,
                text=caption,
                reply_markup=keyboard,
                parse_mode=ParseMode.HTML
            )
        else:
            # Send new message
            msg = await app.send_message(
                chat_id=chat_id,
                text=caption,
                reply_markup=keyboard,
                parse_mode=ParseMode.HTML
            )
            game.msg_id = msg.id
            return msg
    except Exception as e:
        logger.error(f"Send/update error: {e}")
        # If edit fails, send new message
        msg = await app.send_message(
            chat_id=chat_id,
            text=caption,
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML
        )
        game.msg_id = msg.id
        return msg

@app.on_message(filters.command("start"))
async def start_command(client: Client, message: Message):
    """Handle /start command"""
    help_text = (
        "<b>𝐓‌ɪᴄ-𝐓‌ᴧᴄ-𝐓‌σє 𝐁‌σᴛ</b>\n\n"
        "<b>𝐖‌єʟᴄσϻє ᴛσ ᴛʜє υʟᴛɪϻᴧᴛє 𝐓‌ɪᴄ-𝐓‌ᴧᴄ-𝐓‌σє єxᴘєꝛɪєηᴄє!</b>\n\n"
        "<b>𝐂‌σϻϻᴧηᴅs:</b>\n"
        "/newttt - 𝐂‌ꝛєᴧᴛє ᴧ ηєᴡ ɢᴧϻє\n"
        "/join - 𝐉‌σɪη ᴧη єxɪsᴛɪηɢ ɢᴧϻє\n"
        "/mygame - 𝐂‌ʜєᴄᴋ ʏσυꝛ ᴧᴄᴛɪᴠє ɢᴧϻє\n"
        "/stats - 𝐕‌ɪєᴡ ʏσυꝛ sᴛᴧᴛɪsᴛɪᴄs\n"
        "/help - 𝐒‌ʜσᴡ ᴛʜɪs ʜєʟᴘ ϻєssᴧɢє\n\n"
        "<b>𝐇‌σᴡ ᴛσ 𝐏‌ʟᴧʏ:</b>\n"
        "1. 𝐂‌ꝛєᴧᴛє ɢᴧϻє ᴡɪᴛʜ /newttt\n"
        "2. 𝐘‌συꝛ ғꝛɪєηᴅ ᴊσɪηs ᴡɪᴛʜ /join\n"
        "3. 𝐓‌ᴧᴘ ᴧηʏ 𝐆‌𝐑‌𝐄‌𝐄‌𝐍‌ ʙυᴛᴛση ᴛσ sєʟєᴄᴛ\n"
        "4. 𝐓‌ᴧᴘ ᴧɢᴧɪη ᴛσ ᴘʟᴧᴄє ʏσυꝛ ϻᴧꝛᴋ\n"
        "5. 𝐆‌єᴛ 𝟹 ɪη ᴧ ꝛσᴡ ᴛσ ᴡɪη!\n\n"
        "<b>𝐅‌єᴧᴛυꝛєs:</b>\n"
        "• 𝐌‌υʟᴛɪᴘʟє ɢᴧϻєs ɪη σηє ɢꝛσυᴘ\n"
        "• 𝐏‌ʟᴧʏєꝛ ϻєηᴛɪσηs & sᴛᴧᴛs\n"
        "• 𝐁‌єᴧυᴛɪғυʟ ɢꝛєєη ʙυᴛᴛσηs\n"
        "• 𝐓‌υꝛη-ʙᴧsєᴅ ɢᴧϻєᴘʟᴧʏ"
    )
    await message.reply_text(help_text, parse_mode=ParseMode.HTML)

@app.on_message(filters.command("newttt"))
async def new_game_command(client: Client, message: Message):
    """Create new Tic-Tac-Toe game"""
    chat_id = message.chat.id
    
    # Check if user already has a game
    if chat_id in active_games:
        existing_game = active_games[chat_id]
        if existing_game.player1['id'] == message.from_user.id or \
           (existing_game.player2['id'] and existing_game.player2['id'] == message.from_user.id):
            return await message.reply(
                "⛔️ 𝐘‌συ ᴧʟꝛєᴧᴅʏ ʜᴧᴠє ᴧη ᴧᴄᴛɪᴠє ɢᴧϻє!\n"
                "𝐅‌ɪηɪsʜ ɪᴛ σꝛ υsє /newgame ᴛσ ꝛєsᴛᴧꝛᴛ.",
                parse_mode=ParseMode.MARKDOWN
            )
    
    # Create new game
    player1_name = message.from_user.first_name
    game = TicTacToeGame(chat_id, message.from_user.id, player1_name)
    active_games[chat_id] = game
    player_sessions[message.from_user.id] = chat_id
    
    # Send game board
    await send_game_message(chat_id, game)
    
    # Delete command message
    try:
        await message.delete()
    except:
        pass

@app.on_message(filters.command("newgame"))
async def reset_game_command(client: Client, message: Message):
    """Reset existing Tic-Tac-Toe game"""
    chat_id = message.chat.id
    
    if chat_id not in active_games:
        return await message.reply(
            "𝐍‌σ ᴧᴄᴛɪᴠє ɢᴧϻє ғσυηᴅ!\n"
            "𝐔‌sє /newttt ᴛσ ᴄꝛєᴧᴛє ᴧ ηєᴡ ɢᴧϻє.",
            parse_mode=ParseMode.MARKDOWN
        )
    
    game = active_games[chat_id]
    
    # Check if user is a player in this game
    if message.from_user.id not in [game.player1['id'], game.player2['id']]:
        return await message.reply(
            "⛔️ 𝐘‌συ ᴧꝛє ησᴛ ᴘᴧꝛᴛ σғ ᴛʜɪs ɢᴧϻє!",
            parse_mode=ParseMode.MARKDOWN
        )
    
    # Reset game state
    game.board = [''] * 9
    game.current_turn = 'X'
    game.winner = None
    game.game_over = False
    game.moves_count = 0
    game.selected_cell = None
    
    await message.reply(
        "🔄 𝐆‌ᴧϻє ꝛєsᴛᴧꝛᴛєᴅ!\n"
        "❌ 𝐗‌ ɢσєs ғɪꝛsᴛ!",
        parse_mode=ParseMode.MARKDOWN
    )
    
    # Update the main game board message
    await send_game_message(chat_id, game)


@app.on_message(filters.command("join"))
async def join_game_command(client: Client, message: Message):
    """Join existing game as Player 2"""
    chat_id = message.chat.id
    
    if chat_id not in active_games:
        return await message.reply(
            "𝐍‌σ ᴧᴄᴛɪᴠє ɢᴧϻє ғσυηᴅ!\n"
            "𝐔‌sє /newttt ᴛσ ᴄꝛєᴧᴛє ᴧ ɢᴧϻє.",
            parse_mode=ParseMode.MARKDOWN
        )
    
    game = active_games[chat_id]
    
    # Check if already joined
    if game.player2['id']:
        return await message.reply(
            "⛔️ 𝐆‌ᴧϻє ᴧʟꝛєᴧᴅʏ ғυʟʟ!\n"
            "𝐖‌ᴧɪᴛ ғσꝛ ɪᴛ ᴛσ ғɪηɪsʜ σꝛ ᴄꝛєᴧᴛє ᴧ ηєᴡ ɢᴧϻє.",
            parse_mode=ParseMode.MARKDOWN
        )
    
    # Check if trying to join own game
    if message.from_user.id == game.player1['id']:
        return await message.reply(
            "⛔️ 𝐘‌συ ᴄꝛєᴧᴛєᴅ ᴛʜɪs ɢᴧϻє!\n"
            "𝐖‌ᴧɪᴛ ғσꝛ sσϻєσηє єʟsє ᴛσ ᴊσɪη.",
            parse_mode=ParseMode.MARKDOWN
        )
    
    # Join the game
    game.player2['id'] = message.from_user.id
    game.player2['name'] = message.from_user.first_name
    player_sessions[message.from_user.id] = chat_id
    
    await message.reply(
        f"✅ <b>{message.from_user.first_name} ᴊσɪηєᴅ ᴧs 𝐏‌ʟᴧʏєꝛ 𝟸!</b>\n\n"
        f"🎮 <b>𝐆‌ᴧϻє 𝐒‌ᴛᴧꝛᴛєᴅ!</b>\n"
        f"❌ {game.player1['name']} ɢσєs ғɪꝛsᴛ!",
        parse_mode=ParseMode.HTML
    )
    
    # Update game board
    await send_game_message(chat_id, game)

@app.on_callback_query(filters.regex(r"^cell_(\d+)$"))
async def cell_callback(client: Client, query: CallbackQuery):
    """Handle cell selection and moves"""
    chat_id = query.message.chat.id
    
    if chat_id not in active_games:
        return await query.answer("𝐆‌ᴧϻє ησᴛ ғσυηᴅ!", show_alert=True)
    
    game = active_games[chat_id]
    position = int(query.data.split("_")[1])
    
    # Check if game is over
    if game.game_over:
        return await query.answer("𝐆‌ᴧϻє ɪs σᴠєꝛ!", show_alert=True)
    
    # Check if player 2 has joined
    if not game.player2['id']:
        return await query.answer(
            "𝐖‌ᴧɪᴛɪηɢ ғσꝛ 𝐏‌ʟᴧʏєꝛ 𝟸 ᴛσ ᴊσɪη!\n"
            "𝐓‌єʟʟ ᴛʜєϻ ᴛσ υsє /join",
            show_alert=True
        )
    
    # Check if it's user's turn
    current_player = game.get_current_player()
    if query.from_user.id != current_player['id']:
        return await query.answer(
            f"It's {current_player['name']}'s turn!",
            show_alert=True
        )
    
    # Check if cell is valid
    if not game.is_valid_move(position):
        return await query.answer("𝐂‌єʟʟ ᴧʟꝛєᴧᴅʏ ғɪʟʟєᴅ!", show_alert=True)
    
    # Make the move
    success, msg = game.make_move(position, current_player['symbol'])
    
    if success:
        # Update game board
        await send_game_message(chat_id, game)
        await query.answer(f"✅ {msg}", show_alert=False)
    else:
        await query.answer(msg, show_alert=True)

@app.on_callback_query(filters.regex("^(status_info|new_game|view_stats)$"))
async def other_callbacks(client: Client, query: CallbackQuery):
    """Handle other callback buttons"""
    chat_id = query.message.chat.id
    
    if chat_id not in active_games:
        return await query.answer("𝐆‌ᴧϻє ησᴛ ғσυηᴅ!", show_alert=True)
    
    game = active_games[chat_id]
    
    if query.data == "status_info":
        await query.answer("𝐉‌υsᴛ ᴘʟᴧʏ ʏσυꝛ ᴛυꝛη!", show_alert=False)
    
    elif query.data == "new_game":
        # Check if user is player
        if query.from_user.id not in [game.player1['id'], game.player2['id']]:
            return await query.answer(" 𝐍‌σᴛ ʏσυꝛ ɢᴧϻє!", show_alert=True)
        
        # Reset game - FIXED: Don't swap players, just reset
        game.board = [''] * 9
        game.current_turn = 'X'  # X always starts fresh game
        game.winner = None
        game.game_over = False
        game.moves_count = 0
        game.selected_cell = None
        # Players remain the same - NO SWAP for fair play
        
        await send_game_message(chat_id, game)
        await query.answer("🔄 𝐍‌єᴡ 𝐆‌ᴧϻє 𝐒‌ᴛᴧꝛᴛєᴅ!", show_alert=False)
    
    elif query.data == "view_stats":
        p1_wins = game.player1['wins']
        p2_wins = game.player2['wins']
        
        stats_text = (
            f"📊 𝐆‌ᴧϻє 𝐒‌ᴛᴧᴛɪsᴛɪᴄs\n\n"
            f"{game.player1['name']}: {p1_wins} ᴡɪηs\n"
            f"⭕ {game.player2['name']}: {p2_wins} ᴡɪηs\n\n"
            f"🎮 𝐂‌υꝛꝛєηᴛ ɢᴧϻє: {'Over' if game.game_over else 'Active'}"
        )
        
        await query.answer(stats_text, show_alert=True)

@app.on_message(filters.command("mygame"))
async def my_game_command(client: Client, message: Message):
    """Show user's active game"""
    user_id = message.from_user.id
    
    if user_id not in player_sessions:
        return await message.reply(
            "𝐍‌σ ᴧᴄᴛɪᴠє ɢᴧϻє ғσυηᴅ!\n"
            "𝐔‌sє /newttt ᴛσ ᴄꝛєᴧᴛє ᴧ ɢᴧϻє.",
            parse_mode=ParseMode.MARKDOWN
        )
    
    chat_id = player_sessions[user_id]
    
    if chat_id not in active_games:
        del player_sessions[user_id]
        return await message.reply(
            "❌ 𝐆‌ᴧϻє sєssɪση єxᴘɪꝛєᴅ!\n"
            "𝐒‌ᴛᴧꝛᴛ ᴧ ηєᴡ ɢᴧϻє ᴡɪᴛʜ /newttt.",
            parse_mode=ParseMode.MARKDOWN
        )
    
    game = active_games[chat_id]
    caption = get_game_caption(game)
    
    await message.reply(caption, parse_mode=ParseMode.HTML)

@app.on_message(filters.command("stats"))
async def stats_command(client: Client, message: Message):
    """Show user's overall statistics"""
    user_id = message.from_user.id
    total_wins = 0
    total_games = 0
    
    # Count from active games
    for chat_id, game in active_games.items():
        if user_id in [game.player1['id'], game.player2['id']]:
            total_games += 1
            if game.player1['id'] == user_id:
                total_wins += game.player1['wins']
            else:
                total_wins += game.player2['wins']
    
    if total_games > 0:
        win_rate = (total_wins/total_games*100) if total_games > 0 else 0
        stats_text = (
            f"📊 <b>𝐘‌συꝛ 𝐒‌ᴛᴧᴛɪsᴛɪᴄs</b>\n\n"
            f"🎮 𝐀‌ᴄᴛɪᴠє 𝐆‌ᴧϻєs: {total_games}\n"
            f" 𝐓‌σᴛᴧʟ 𝐖‌ɪηs: {total_wins}\n"
            f"🎯 𝐖‌ɪη 𝐑‌ᴧᴛє: {win_rate:.1f}%\n\n"
            f"<b>𝐊‌єєᴘ ᴘʟᴧʏɪηɢ ᴛσ ɪϻᴘꝛσᴠє</b>"
        )
    else:
        stats_text = "📊 𝐍‌σ ɢᴧϻєs ᴘʟᴧʏєᴅ ʏєᴛ!\n\n𝐒‌ᴛᴧꝛᴛ ᴡɪᴛʜ /newttt"
    
    await message.reply(stats_text, parse_mode=ParseMode.HTML)

@app.on_message(filters.command("help"))
async def help_command(client: Client, message: Message):
    """Show help message"""
    await message.reply_text(
        "<b>𝐍‌єєᴅ 𝐇‌єʟᴘ?</b>\n\n"
        "<b>𝐐‌υɪᴄᴋ 𝐒‌ᴛᴧꝛᴛ:</b>\n"
        "1. /newttt - 𝐂‌ꝛєᴧᴛє 𝐆‌ᴧϻє\n"
        "2. /join - 𝐉‌σɪη 𝐆‌ᴧϻє\n"
        "3. 𝐓‌ᴧᴘ ɢꝛєєη ʙυᴛᴛσηs ᴛσ ᴘʟᴧʏ\n\n"
        "<b>𝐓‌ɪᴘs:</b>\n"
        "• 𝐗‌ ᴧʟᴡᴧʏs ɢσєs ғɪꝛsᴛ\n"
        "• 𝐆‌єᴛ 𝟹 ɪη ᴧ ꝛσᴡ ᴛσ ᴡɪη\n"
        "• 𝐁‌ʟσᴄᴋ ʏσυꝛ σᴘᴘσηєηᴛ!\n\n"
        "𝐔‌sє /start ғσꝛ ғυʟʟ 𝐇‌єʟᴘ",
        parse_mode=ParseMode.HTML
    )

if __name__ == "__main__":
    logger.info("⭕ Tic-Tac-Toe Bot Started - Full Featured & Fixed")
    app.run()
