import asyncio
import logging
from datetime import datetime
from telethon import TelegramClient, events, Button
from telethon.tl import types
from telethon.tl.types import UpdateBotChatInviteRequester
from telethon.tl.functions.messages import HideChatJoinRequestRequest, EditMessageRequest
from telethon.tl.types import ReplyInlineMarkup, KeyboardButtonRow, KeyboardButtonUrl
from telethon.errors import FloodWaitError, UserPrivacyRestrictedError
import colorama
from colorama import Fore, Style
import json
import os
import shutil
import random

colorama.init(autoreset=True)

# Configuration
API_ID = 38579502
API_HASH = '54e8f329157c90e13019b30711703b5d'
BOT_TOKEN = '8587335003:AAEiP2dfBAur1wRest2Zo-LvH_T5V3G5Jf4'
PHONE_NUMBER = '+918888333004'
MESSAGE_STORAGE_CHANNEL = 'https://t.me/teamacetradestorage'
TARGET_CHANNEL = 'https://t.me/+v2AlAyXKuyYwN2U1'

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SESSION_USER = os.path.join(SCRIPT_DIR, 'godfather_user')
SESSION_BOT = os.path.join(SCRIPT_DIR, 'godfather_bot')
BACKUP_DIR = os.path.join(SCRIPT_DIR, 'session_backups')
SENT_USERS_FILE = os.path.join(SCRIPT_DIR, 'sent_users.json')

os.makedirs(BACKUP_DIR, exist_ok=True)

logging.basicConfig(
    level=logging.WARNING,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(SCRIPT_DIR, 'bot_errors.log')),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

class GodfatherBot:
    def __init__(self):
        self.client = None
        self.bot_client = None
        self.storage_channel = None
        self.storage_channel_bot = None
        self.target_channel = None
        self.target_channel_bot = None
        self.storage_messages = []
        self.sent_users = self.load_sent_users()
        self.target_channel_id = None

    def print_status(self, message, status_type="INFO"):
        timestamp = datetime.now().strftime("%H:%M:%S")
        colors = {
            "INFO": Fore.CYAN,
            "SUCCESS": Fore.GREEN,
            "WARNING": Fore.YELLOW,
            "ERROR": Fore.RED,
            "PROCESS": Fore.MAGENTA,
            "MEMBER": Fore.BLUE,
            "MEDIA": Fore.LIGHTMAGENTA_EX,
        }
        color = colors.get(status_type, Fore.WHITE)
        print(f"{color}[{timestamp}] {message}{Style.RESET_ALL}")
        if status_type == "ERROR":
            logger.error(message)

    def backup_sessions(self):
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            for session_name in [SESSION_USER, SESSION_BOT]:
                session_file = f"{session_name}.session"
                if os.path.exists(session_file):
                    backup_file = os.path.join(BACKUP_DIR, f"{os.path.basename(session_name)}_{timestamp}.session")
                    shutil.copy2(session_file, backup_file)
            self.cleanup_old_backups()
        except Exception as e:
            self.print_status(f"Backup warning: {str(e)}", "WARNING")

    def cleanup_old_backups(self):
        try:
            for session_type in ['godfather_user', 'godfather_bot']:
                backups = sorted([f for f in os.listdir(BACKUP_DIR) if f.startswith(session_type)], reverse=True)
                for old_backup in backups[10:]:
                    os.remove(os.path.join(BACKUP_DIR, old_backup))
        except:
            pass

    def load_sent_users(self):
        if os.path.exists(SENT_USERS_FILE):
            try:
                with open(SENT_USERS_FILE, 'r') as f:
                    return set(json.load(f))
            except:
                return set()
        return set()

    def save_sent_users(self):
        try:
            with open(SENT_USERS_FILE, 'w') as f:
                json.dump(list(self.sent_users), f)
        except Exception as e:
            self.print_status(f"Failed to save: {str(e)}", "ERROR")

    def detect_media_type(self, message):
        if not message.media:
            return "text"
        if hasattr(message.media, 'photo'):
            return "photo"
        if hasattr(message.media, 'document'):
            doc = message.media.document
            if doc.attributes:
                for attr in doc.attributes:
                    if isinstance(attr, types.DocumentAttributeVideo):
                        return "video_circle" if attr.round_message else "video"
                    elif isinstance(attr, types.DocumentAttributeAudio):
                        return "voice" if attr.voice else "audio"
            return "document"
        return "other"

    async def initialize_bot(self):
        try:
            self.print_status("🚀 Initializing GODFATHER Bot...", "PROCESS")

            self.client = TelegramClient(SESSION_USER, API_ID, API_HASH)
            await self.client.start(phone=PHONE_NUMBER)
            self.print_status("✅ User client connected", "SUCCESS")

            self.bot_client = TelegramClient(SESSION_BOT, API_ID, API_HASH, catch_up=True)
            await self.bot_client.start(bot_token=BOT_TOKEN)
            self.print_status("✅ Bot client connected", "SUCCESS")

            self.storage_channel = await self.client.get_entity(MESSAGE_STORAGE_CHANNEL)
            self.storage_channel_bot = await self.bot_client.get_entity(MESSAGE_STORAGE_CHANNEL)
            self.print_status(f"📦 Storage: {self.storage_channel.title}", "SUCCESS")

            self.target_channel = await self.client.get_entity(TARGET_CHANNEL)
            self.target_channel_bot = await self.bot_client.get_entity(self.target_channel)
            self.target_channel_id = self.target_channel.id
            self.print_status(f"🎯 Target: {self.target_channel.title} (ID: {self.target_channel_id})", "SUCCESS")

            messages_data = []
            async for message in self.client.iter_messages(self.storage_channel, limit=None):
                if message.text or message.media:
                    media_type = self.detect_media_type(message)
                    messages_data.append({'id': message.id, 'media_type': media_type})
                    self.print_status(f"📎 Msg {message.id}: {media_type}", "MEDIA")

            self.storage_messages = list(reversed(messages_data))
            self.print_status(f"✅ Loaded {len(self.storage_messages)} messages", "SUCCESS")

            self.backup_sessions()
            await self.process_pending_requests()

        except Exception as e:
            self.print_status(f"❌ Init failed: {str(e)}", "ERROR")
            raise

    async def send_welcome_messages(self, user_id):
        try:
            self.print_status(f"🤖 BOT sending to User ID: {user_id}", "PROCESS")
            sent_count = 0
            last_fwd_id = None

            for i, msg_data in enumerate(self.storage_messages):
                try:
                    media_type = msg_data['media_type']

                    fwd = await self.bot_client.forward_messages(
                        entity=user_id,
                        messages=msg_data['id'],
                        from_peer=self.storage_channel_bot,
                        drop_author=True
                    )

                    if isinstance(fwd, list):
                        last_fwd_id = fwd[-1].id if fwd else None
                    else:
                        last_fwd_id = fwd.id

                    sent_count += 1
                    self.print_status(f"✅ BOT sent {media_type} message {i+1}", "SUCCESS")
                    await asyncio.sleep(1)

                except UserPrivacyRestrictedError:
                    self.print_status(f"⚠️ Privacy restricted for user {user_id}", "WARNING")
                    break
                except FloodWaitError as e:
                    self.print_status(f"⏳ Flood wait: {e.seconds}s", "WARNING")
                    await asyncio.sleep(e.seconds)
                    continue
                except Exception as e:
                    self.print_status(f"❌ Message {i+1} failed: {str(e)}", "ERROR")
                    break

            if sent_count > 0 and last_fwd_id is not None:
                self.sent_users.add(user_id)
                self.save_sent_users()
                self.print_status(f"✅ SUCCESS! BOT sent {sent_count} messages", "SUCCESS")

                input_peer = await self.bot_client.get_input_entity(user_id)
                await self.bot_client(EditMessageRequest(
                    peer=input_peer,
                    id=last_fwd_id,
                    reply_markup=ReplyInlineMarkup(rows=[
                        KeyboardButtonRow(buttons=[
                            KeyboardButtonUrl(
                                text='Click here to Join the Community 👑',
                                url='https://t.me/teamacetrading?text=Community'
                            )
                        ])
                    ])
                ))
                self.print_status(f"✅ Added join-community button to last message for {user_id}", "SUCCESS")

            else:
                self.print_status(f"❌ BOT failed to send messages", "ERROR")

        except Exception as e:
            self.print_status(f"❌ BOT send failed: {str(e)}", "ERROR")

    async def approve_join_request(self, user_id):
        """Approve a single join request"""
        try:
            await self.bot_client(HideChatJoinRequestRequest(
                peer=self.target_channel_bot,
                user_id=user_id,
                approved=True
            ))
            self.print_status(f"✅ Auto-approved User ID: {user_id}", "SUCCESS")
            return True
        except Exception as e:
            self.print_status(f"⚠️ Could not approve User ID {user_id}: {str(e)}", "WARNING")
            return False

    async def process_pending_requests(self):
        """Process all pending join requests on startup"""
        try:
            from telethon.tl.functions.messages import GetChatInviteImportersRequest
            from telethon.tl.types import InputUserEmpty

            self.print_status("🔍 Checking for pending join requests...", "PROCESS")

            all_requests = []
            offset_date = None
            offset_user = InputUserEmpty()

            while True:
                result = await self.client(GetChatInviteImportersRequest(
                    peer=self.target_channel,
                    requested=True,
                    offset_date=offset_date,
                    offset_user=offset_user,
                    limit=100
                ))

                if not result.importers:
                    break

                all_requests.extend(result.importers)

                if len(result.importers) < 100:
                    break

                last_importer = result.importers[-1]
                offset_date = last_importer.date
                offset_user = await self.client.get_input_entity(last_importer.user_id)

                await asyncio.sleep(0.5)

            if all_requests:
                self.print_status(f"📋 Found {len(all_requests)} pending requests", "INFO")
                self.print_status("🚀 Auto-approving all pending requests...", "PROCESS")

                approved_count = 0
                for req in all_requests:
                    if await self.approve_join_request(req.user_id):
                        approved_count += 1
                        if req.user_id not in self.sent_users:
                            await self.send_welcome_messages(req.user_id)
                    await asyncio.sleep(1)

                self.print_status(f"✅ Approved {approved_count}/{len(all_requests)} pending requests", "SUCCESS")
            else:
                self.print_status("✅ No pending requests found", "INFO")

        except Exception as e:
            self.print_status(f"⚠️ Error processing pending requests: {str(e)}", "WARNING")

    async def start_monitoring(self):
        self.print_status("👂 BOT monitoring UpdateBotChatInviteRequester...", "PROCESS")

        @self.bot_client.on(events.Raw(types.UpdateBotChatInviteRequester))
        async def handle_join_request(event):
            try:
                if event.peer.channel_id != self.target_channel_id:
                    return

                self.print_status(f"🔔 Join request detected!", "INFO")
                user_id = event.user_id

                await self.approve_join_request(user_id)

                if user_id in self.sent_users:
                    self.print_status(f"⏭️ User {user_id} already received messages", "INFO")
                    return

                self.print_status(f"🎉 NEW JOIN REQUEST! User ID: {user_id}", "MEMBER")
                await self.send_welcome_messages(user_id)

            except Exception as e:
                self.print_status(f"❌ Handler error: {str(e)}", "ERROR")

        self.print_status("✅ BOT listening!", "SUCCESS")
        self.print_status("👉 Submit a join request now!", "INFO")

        await self.bot_client.run_until_disconnected()

    async def run(self):
        try:
            self.print_banner()
            await self.initialize_bot()
            await self.start_monitoring()
        except KeyboardInterrupt:
            self.print_status("🛑 Stopped", "WARNING")
        except Exception as e:
            self.print_status(f"💥 Fatal: {str(e)}", "ERROR")
        finally:
            await self.cleanup()

    def print_banner(self):
        print(f"""
{Fore.CYAN}{'='*70}
{Fore.YELLOW}   🎯 GODFATHER BOT - PRODUCTION READY 🎯
{Fore.CYAN}{'='*70}
{Fore.GREEN}✅ USER resolves private invite links
{Fore.GREEN}✅ BOT gets entities from resolved objects
{Fore.GREEN}✅ AUTO-APPROVES all pending + new requests
{Fore.GREEN}✅ Sends welcome messages (1 sec delay)
{Fore.CYAN}{'='*70}{Style.RESET_ALL}
""")

    async def cleanup(self):
        self.print_status("🧹 Cleaning up...", "PROCESS")
        self.save_sent_users()
        self.backup_sessions()
        try:
            if self.client and self.client.is_connected():
                await self.client.disconnect()
            if self.bot_client and self.bot_client.is_connected():
                await self.bot_client.disconnect()
        except:
            pass
        self.print_status("✅ Cleanup complete", "SUCCESS")

async def main():
    bot = GodfatherBot()
    await bot.run()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print(f"\n{Fore.YELLOW}👋 Bot stopped{Style.RESET_ALL}")
    except Exception as e:
        print(f"\n{Fore.RED}💥 Error: {str(e)}{Style.RESET_ALL}")