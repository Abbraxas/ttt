#!/usr/bin/env python3
"""
Axiom Chess Bot - WITH PROPER BOARD IMAGES
Green/Blue Buttons + Real-time Image Updates
"""

import os
import logging
import chess
import io
from pyrogram import Client, filters
from pyrogram.types import Message, InlineKeyboardButton, InlineKeyboardMarkup, CallbackQuery, InputMediaPhoto
from pyrogram.enums import ButtonStyle, ParseMode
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

app = Client("chess_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)

# Load fonts
try:
    FONT = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 36)
    FONT_SMALL = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 20)
except:
    FONT = ImageFont.load_default()
    FONT_SMALL = ImageFont.load_default()

games = {}

# Unicode Chess Pieces
PIECES = {
    'P': '♙', 'N': '♘', 'B': '♗', 'R': '♖', 'Q': '', 'K': '♔',
    'p': '♟', 'n': '♞', 'b': '♝', 'r': '♜', 'q': '♛', 'k': '♚'
}

def get_piece_symbol(piece):
    if piece is None: return ''
    return PIECES.get(piece.symbol(), '')

def draw_chess_board_image(board: chess.Board, selected_square: int = None) -> io.BytesIO:
    """Draw chess board with pieces using PIL"""
    size = 600
    cell = size // 8
    img = Image.new('RGB', (size, size + 60), '#1a1a2e')  # Extra space for status
    d = ImageDraw.Draw(img)
    
    # Draw checkerboard
    for rank in range(8):
        for file in range(8):
            square = chess.square(file, 7 - rank)  # Flip for visual
            is_light = (rank + file) % 2 == 0
            
            # Colors
            if is_light:
                color = '#f0d9b5'  # Light beige
            else:
                color = '#b58863'  # Dark brown
            
            # Highlight selected square
            if square == selected_square:
                color = '#fff599'  # Yellow highlight
            
            x1 = file * cell
            y1 = rank * cell
            x2 = x1 + cell
            y2 = y1 + cell
            
            d.rectangle([x1, y1, x2, y2], fill=color)
            
            # Draw piece
            piece = board.piece_at(square)
            if piece:
                symbol = get_piece_symbol(piece)
                # White pieces in black, Black pieces in white for contrast
                text_color = '#000' if piece.color == chess.WHITE else '#fff'
                
                # Center the piece
                bbox = d.textbbox((0, 0), symbol, font=FONT)
                text_width = bbox[2] - bbox[0]
                text_height = bbox[3] - bbox[1]
                text_x = x1 + (cell - text_width) // 2
                text_y = y1 + (cell - text_height) // 2
                
                d.text((text_x, text_y), symbol, fill=text_color, font=FONT)
    
    # Draw coordinates
    for i in range(8):
        # Files (a-h)
        file_letter = chr(ord('a') + i)
        d.text((i * cell + cell - 20, size - 18), file_letter, fill='#fff', font=FONT_SMALL)
        # Ranks (1-8)
        d.text((2, (7-i) * cell + 2), str(i+1), fill='#fff', font=FONT_SMALL)
    
    # Draw status bar at bottom
    status_y = size
    d.rectangle([0, status_y, size, size + 60], fill='#000')
    
    turn = "White's Turn" if board.turn == chess.WHITE else "Black's Turn"
    if board.is_checkmate():
        winner = "Black" if board.turn == chess.WHITE else "White"
        status = f"CHECKMATE! {winner} Wins!"
    elif board.is_stalemate():
        status = "STALEMATE! Draw"
    elif board.is_check():
        status = f"{turn} (CHECK!)"
    else:
        status = turn
    
    d.text((10, status_y + 20), status, fill='#0f0' if board.turn == chess.WHITE else '#f00', font=FONT)
    
    buf = io.BytesIO()
    img.save(buf, 'PNG')
    buf.seek(0)
    return buf

def create_chess_keyboard(board: chess.Board, selected_square: int = None) -> InlineKeyboardMarkup:
    """Create 8x8 keyboard with ButtonStyles"""
    keyboard = []
    
    for rank in range(7, -1, -1):  # 8 to 1 (bottom to top for White)
        row_buttons = []
        for file in range(8):  # a to h
            square = chess.square(file, rank)
            piece = board.piece_at(square)
            symbol = get_piece_symbol(piece)
            
            # Checkerboard pattern
            is_light = (rank + file) % 2 == 0
            
            if square == selected_square:
                style = ButtonStyle.DANGER  # Red for selection
            elif is_light:
                style = ButtonStyle.SUCCESS  # Green
            else:
                style = ButtonStyle.PRIMARY  # Blue
            
            sq_name = chess.square_name(square)
            btn = InlineKeyboardButton(
                text=f"{symbol}" if symbol else "·",
                callback_data=f"sq_{sq_name}",
                style=style
            )
            row_buttons.append(btn)
        keyboard.append(row_buttons)
    
    # Status row
    turn = "White" if board.turn == chess.WHITE else "Black"
    if board.is_checkmate():
        status = f"🏆 {turn} Wins!"
    elif board.is_check():
        status = f"️ {turn}'s Turn (CHECK!)"
    else:
        status = f"{turn}'s Turn"
    
    keyboard.append([InlineKeyboardButton(f"♟ {status}", callback_data="status")])
    keyboard.append([InlineKeyboardButton("🔄 New Game", callback_data="new_game", style=ButtonStyle.DANGER)])
    
    return InlineKeyboardMarkup(keyboard)

async def send_or_edit_board(chat_id: int, board: chess.Board, selected: int = None, message=None, caption: str = ""):
    """Send new board or edit existing one"""
    img = draw_chess_board_image(board, selected)
    keyboard = create_chess_keyboard(board, selected)
    
    try:
        if message:
            await message.edit_media(
                InputMediaPhoto(media=img, caption=caption),
                reply_markup=keyboard
            )
        else:
            await app.send_photo(chat_id, photo=img, caption=caption, reply_markup=keyboard)
    except Exception as e:
        logger.error(f"Send error: {e}")

@app.on_message(filters.command("start"))
async def start_cmd(client: Client, message: Message):
    text = (
        "♟ **Axiom Chess Bot**\n\n"
        "**How to Play:**\n"
        "1. Tap your piece to select (turns Red)\n"
        "2. Tap valid square to move\n"
        "3. Board image updates automatically!\n\n"
        "/new - Start new game"
    )
    await message.reply_text(text, parse_mode=ParseMode.MARKDOWN)

@app.on_message(filters.command("new"))
async def new_game_cmd(client: Client, message: Message):
    chat_id = message.chat.id
    board = chess.Board()
    games[chat_id] = {'board': board, 'selected': None}
    
    caption = "♟ **New Game Started!**\nWhite to move.\n\nSelect a piece to begin!"
    await send_or_edit_board(chat_id, board, None, caption=caption)

@app.on_callback_query(filters.regex(r"^sq_([a-h][1-8])$"))
async def square_click(client: Client, query: CallbackQuery):
    chat_id = query.message.chat.id
    if chat_id not in games:
        return await query.answer("Start with /new", show_alert=True)
    
    game_data = games[chat_id]
    board = game_data['board']
    selected = game_data['selected']
    target_sq = chess.parse_square(query.data.split("_")[1])
    
    # No piece selected
    if selected is None:
        piece = board.piece_at(target_sq)
        if piece and piece.color == board.turn:
            game_data['selected'] = target_sq
            caption = f"Selected {chess.square_name(target_sq).upper()}. Now tap destination."
            await send_or_edit_board(chat_id, board, target_sq, query.message, caption)
            await query.answer()
        else:
            await query.answer("Select your own piece!", show_alert=True)
    else:
        # Same square - deselect
        if selected == target_sq:
            game_data['selected'] = None
            caption = "♟ Game in progress. Select a piece."
            await send_or_edit_board(chat_id, board, None, query.message, caption)
            await query.answer()
            return
        
        # Try move
        move = chess.Move(selected, target_sq)
        
        # Auto-promote to Queen
        if move.promotion is None and board.piece_at(selected).piece_type == chess.PAWN:
            if target_sq >= 56 or target_sq <= 7:
                move.promotion = chess.QUEEN
        
        if move in board.legal_moves:
            board.push(move)
            game_data['selected'] = None
            
            # Update caption
            turn = "White" if board.turn == chess.WHITE else "Black"
            if board.is_checkmate():
                caption = f"🏆 **CHECKMATE! {turn} Wins!**"
            elif board.is_check():
                caption = f"️ **{turn}'s Turn (CHECK!)**"
            else:
                caption = f"**{turn}'s Turn**\nSelect a piece to move."
            
            await send_or_edit_board(chat_id, board, None, query.message, caption)
            await query.answer("Move successful!")
        else:
            # Maybe select new piece
            piece = board.piece_at(target_sq)
            if piece and piece.color == board.turn:
                game_data['selected'] = target_sq
                caption = f"Selected {chess.square_name(target_sq).upper()}. Tap destination."
                await send_or_edit_board(chat_id, board, target_sq, query.message, caption)
                await query.answer()
            else:
                await query.answer("Invalid move!", show_alert=True)

@app.on_callback_query(filters.regex("^(new_game|status)$"))
async def other_callbacks(client: Client, query: CallbackQuery):
    if query.data == "new_game":
        chat_id = query.message.chat.id
        board = chess.Board()
        games[chat_id] = {'board': board, 'selected': None}
        caption = "♟ **New Game!**\nWhite to move."
        await send_or_edit_board(chat_id, board, None, query.message, caption)
        await query.answer("Game restarted!")
    else:
        await query.answer()

if __name__ == "__main__":
    logger.info("♟ Chess Bot Started - With Images")
    app.run()
