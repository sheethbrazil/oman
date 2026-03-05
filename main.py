import os
import json
import asyncio
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional, Dict, Any

import discord
from discord.ext import commands
from discord import app_commands

# =========================
# CONFIG (IDs INSIDE CODE)
# =========================
GUILD_ID = 1407568064987533473

PANEL_CHANNEL_ID = 1468769718029779146
TICKET_CATEGORY_ID = 1468769662841126955

SUPPORT_ROLE_ID = 1471958610526343188
ADMIN_ROLE_ID = 1466102368356798801

LOG_CHANNEL_ID = 1479217321074753606
RATING_CHANNEL_ID = 1477410714158371050

EMBED_COLOR = 0x7208F5  # #7208f5

SUCCESS_ICON = "https://media.discordapp.net/attachments/1395389318628905063/1479219099161727037/copyright-success.png"
WAIT_ICON = "https://media.discordapp.net/attachments/1395389318628905063/1479219099572633631/copyright-wait.png"

# Ticket rules (Arabic) for Some Information
AR_INFO_TEXT = (
    "هل أنت متأكد من فتح التذكرة؟\n\n"
    "في حال الموافقة:\n\n"
    "• المحتوى الموجود داخل التذكرة خاص بالدعم، ولا يسمح بنشره أو تسجيله أو مشاركته مع أي شخص خارج التذكرة.\n\n"
    "• لا يسمح بعمل نسخة أو أخذ لقطات شاشة لمحتوى التذكرة دون إذن الإدارة.\n\n"
    "• يحق لك الاعتراض على أي قرار يتم اتخاذه ضدك أثناء استخدام التكت، ولكن يجب تقديم دليل إذا كان لديك.\n\n"
    "• تحتفظ الإدارة بحق مراجعة التذكرة واتخاذ الإجراء المناسب عند الحاجة.\n\n"
    "• قد يتم استخدام محتوى التذكرة كدليل في حال مخالفة القوانين أثناء التحدث مع الإدارة."
)

# Panel text
PANEL_TITLE = "Ticket System"
PANEL_DESC = (
    "Welcome to the ticket system, here you can open a ticket and\n"
    "get help from the staff team.\n\n"
    "*Please read the rules before opening a ticket.*"
)
SELECT_PLACEHOLDER = "Please select a type to open a ticket."

# Modal
MODAL_TITLE = "Ticket System"
MODAL_WARNING = "This form will be submitted to Turki. Do not share passwords or other sensitive information."
REASON_LABEL = "Reason"
REASON_PLACEHOLDER = "Please provide all the details of the reason for opening the ticket."

# Ticket inside channel
TICKET_WAIT_TITLE_SUPPORT = "Ticket Created - Support Ticket"
TICKET_WAIT_TITLE_ADMIN = "Ticket Created - Administrator Ticket"
TICKET_WAIT_DESC = (
    "Please wait for the staff to assist you.\n"
    "To save time, please write the full reason for opening the ticket."
)
REASON_EMBED_TITLE = "Ticket System - Reason"

# Claim text
CLAIM_TEXT = "The ticket has been claimed by {user}."

# Ticket created ephemeral
CREATED_TEXT = "Your ticket has been created successfully. Please head over to {channel}."

# Close DM text (NO BUTTONS)
CLOSE_DM_TEMPLATE = (
    "Your ticket has been closed.\n\n"
    "Opened By: {opened_by}\n"
    "Claimed By: {claimed_by}\n"
    "Reason: {reason}\n"
    "Closed By: {closed_by}\n\n"
    "Opened At: {opened_at}\n"
    "Closed At: {closed_at}\n\n"
    "Ticket ID: {ticket_id}"
)

# Protections
MAX_OPEN_TICKETS_PER_USER = 1
COOLDOWN_SECONDS = 30 * 60  # نصف ساعة

# Data file
DATA_FILE = "ticket_data.json"

# =========================
# Shortcuts (Edit these)
# =========================
# Exact match only: if user sends message content == key, bot replies value.
SHORTCUTS: Dict[str, str] = {
    # أمثلة — عدلها مثل ما تبي:
    "stack": "stack: Please provide the stack details (error + screenshot + steps).",
    "s": "s: This is a sample shortcut. Edit it in SHORTCUTS dict.",
}

# If you want to ignore shortcuts inside ticket channels:
IGNORE_SHORTCUTS_IN_TICKETS = True


# =========================
# Helpers
# =========================
def utc_now() -> datetime:
    return datetime.now(timezone.utc)

def fmt_dt(dt: datetime) -> str:
    # Example: Thursday, February 26, 2026 3:13 PM (local time)
    return dt.astimezone().strftime("%A, %B %d, %Y %I:%M %p")

def load_data() -> Dict[str, Any]:
    if not os.path.exists(DATA_FILE):
        return {
            "counter": 0,
            "open_by_user": {},         # str(user_id) -> channel_id
            "tickets": {},              # str(channel_id) -> ticket dict
            "last_create": {},          # str(user_id) -> unix_ts
            "rated": {},                # str(ticket_id) -> True
        }
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        # fallback
        return {
            "counter": 0,
            "open_by_user": {},
            "tickets": {},
            "last_create": {},
            "rated": {},
        }

def save_data(data: Dict[str, Any]) -> None:
    tmp = DATA_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, DATA_FILE)

def is_staff(member: discord.Member) -> bool:
    role_ids = {r.id for r in member.roles}
    return SUPPORT_ROLE_ID in role_ids or ADMIN_ROLE_ID in role_ids

def has_manage_guild(member: discord.Member) -> bool:
    return member.guild_permissions.manage_guild or member.guild_permissions.administrator

def roles_for_type(guild: discord.Guild, ticket_type: str) -> list[discord.Role]:
    support = guild.get_role(SUPPORT_ROLE_ID)
    admin = guild.get_role(ADMIN_ROLE_ID)
    if ticket_type == "Administrator":
        return [r for r in [admin] if r]
    # Support: support + admin
    return [r for r in [support, admin] if r]

def make_embed(title: str, description: str, *, author_icon: Optional[str] = None) -> discord.Embed:
    e = discord.Embed(title=title, description=description, color=EMBED_COLOR)
    if author_icon:
        e.set_author(name="Ticket System", icon_url=author_icon)
    return e

async def safe_dm(user: discord.abc.User, content: Optional[str] = None, embed: Optional[discord.Embed] = None, view: Optional[discord.ui.View] = None):
    try:
        await user.send(content=content, embed=embed, view=view)
    except discord.Forbidden:
        pass


# =========================
# Bot Setup
# =========================
intents = discord.Intents.default()
intents.guilds = True
intents.members = True
intents.messages = True
intents.message_content = True  # needed for shortcuts

bot = commands.Bot(command_prefix="!", intents=intents)


# =========================
# Ticket Modal
# =========================
class TicketReasonModal(discord.ui.Modal):
    def __init__(self, ticket_type: str):
        super().__init__(title=MODAL_TITLE)
        self.ticket_type = ticket_type

        self.reason_input = discord.ui.TextInput(
            label=REASON_LABEL,
            placeholder=REASON_PLACEHOLDER,
            style=discord.TextStyle.paragraph,
            required=True,
            max_length=1000
        )
        self.add_item(self.reason_input)

    async def on_submit(self, interaction: discord.Interaction):
        data = load_data()
        uid = str(interaction.user.id)

        # 1) open ticket limit
        if uid in data["open_by_user"]:
            ch_id = data["open_by_user"][uid]
            await interaction.response.send_message(
                embed=make_embed("Ticket System", f"You already have an open ticket: <#{ch_id}>", author_icon=None),
                ephemeral=True
            )
            return

        # 2) cooldown 30 minutes
        now_ts = int(utc_now().timestamp())
        last = int(data["last_create"].get(uid, 0))
        remaining = COOLDOWN_SECONDS - (now_ts - last)
        if remaining > 0:
            mins = remaining // 60
            secs = remaining % 60
            await interaction.response.send_message(
                embed=make_embed("Ticket System", f"You can open a new ticket in **{mins}m {secs}s**.", author_icon=None),
                ephemeral=True
            )
            return

        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("This can only be used inside the server.", ephemeral=True)
            return

        # Increase counter + create channel name
        data["counter"] = int(data.get("counter", 0)) + 1
        ticket_number = data["counter"]
        channel_name = f"ticket-{ticket_number:03d}"

        category = guild.get_channel(TICKET_CATEGORY_ID)
        if not isinstance(category, discord.CategoryChannel):
            await interaction.response.send_message("Ticket category is not configured correctly.", ephemeral=True)
            return

        # Permission overwrites
        overwrites: Dict[discord.abc.Snowflake, discord.PermissionOverwrite] = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
        }

        # Staff roles
        staff_roles = roles_for_type(guild, self.ticket_type)
        for r in staff_roles:
            overwrites[r] = discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True)

        # Create channel
        channel = await guild.create_text_channel(
            name=channel_name,
            category=category,
            overwrites=overwrites,
            topic=f"Ticket {ticket_number} | Type: {self.ticket_type} | User: {interaction.user.id}"
        )

        # Save ticket data
        opened_at = utc_now()
        ticket_id = ticket_number  # use the counter as ticket ID
        reason = self.reason_input.value.strip()

        data["open_by_user"][uid] = channel.id
        data["last_create"][uid] = now_ts
        data["tickets"][str(channel.id)] = {
            "ticket_id": ticket_id,
            "user_id": interaction.user.id,
            "ticket_type": self.ticket_type,
            "reason": reason,
            "opened_at": int(opened_at.timestamp()),
            "claimed_by": None,
            "closed_by": None,
            "closed_at": None
        }
        save_data(data)

        # Ephemeral created message with SUCCESS_ICON
        created_embed = make_embed(
            "Ticket System",
            CREATED_TEXT.format(channel=channel.mention),
            author_icon=SUCCESS_ICON
        )
        await interaction.response.send_message(embed=created_embed, ephemeral=True)

        # Send inside ticket channel: main wait embed + reason embed + controls
        title = TICKET_WAIT_TITLE_SUPPORT if self.ticket_type == "Support" else TICKET_WAIT_TITLE_ADMIN
        wait_embed = make_embed(title, TICKET_WAIT_DESC, author_icon=WAIT_ICON)

        reason_embed = make_embed(REASON_EMBED_TITLE, reason, author_icon=None)

        view = TicketControlsView(channel_id=channel.id)
        await channel.send(embed=wait_embed)
        await channel.send(embed=reason_embed)
        await channel.send(view=view)

        # Log open
        log_ch = guild.get_channel(LOG_CHANNEL_ID)
        if isinstance(log_ch, discord.TextChannel):
            log_embed = make_embed(
                "Ticket Log",
                f"Ticket **#{ticket_id:03d}** created by {interaction.user.mention} in {channel.mention}\n"
                f"Type: **{self.ticket_type}**",
                author_icon=SUCCESS_ICON
            )
            await log_ch.send(embed=log_embed)


# =========================
# Options View (Claim)
# =========================
class ClaimOnlyView(discord.ui.View):
    def __init__(self, channel_id: int):
        super().__init__(timeout=60)
        self.channel_id = channel_id

    @discord.ui.button(label="Claim", style=discord.ButtonStyle.success)
    async def claim_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not isinstance(interaction.user, discord.Member) or not is_staff(interaction.user):
            await interaction.response.send_message("Only staff can claim tickets.", ephemeral=True)
            return

        data = load_data()
        t = data["tickets"].get(str(self.channel_id))
        if not t:
            await interaction.response.send_message("Ticket data not found.", ephemeral=True)
            return

        if t.get("claimed_by"):
            await interaction.response.send_message("This ticket is already claimed.", ephemeral=True)
            return

        t["claimed_by"] = interaction.user.id
        data["tickets"][str(self.channel_id)] = t
        save_data(data)

        channel = interaction.guild.get_channel(self.channel_id) if interaction.guild else None
        if isinstance(channel, discord.TextChannel):
            claim_embed = make_embed(
                "Ticket System",
                CLAIM_TEXT.format(user=interaction.user.mention),
                author_icon=SUCCESS_ICON
            )
            await channel.send(embed=claim_embed)

        # Log claim
        log_ch = interaction.guild.get_channel(LOG_CHANNEL_ID) if interaction.guild else None
        if isinstance(log_ch, discord.TextChannel):
            await log_ch.send(embed=make_embed(
                "Ticket Log",
                f"{interaction.user.mention} claimed <#{self.channel_id}>",
                author_icon=SUCCESS_ICON
            ))

        await interaction.response.send_message("Claimed.", ephemeral=True)


# =========================
# Rating View (DM)
# =========================
class RatingView(discord.ui.View):
    def __init__(self, ticket_id: int, opener_id: int, staff_id: Optional[int]):
        super().__init__(timeout=180)
        self.ticket_id = ticket_id
        self.opener_id = opener_id
        self.staff_id = staff_id

    async def submit_rating(self, interaction: discord.Interaction, stars: int):
        # only opener can rate
        if interaction.user.id != self.opener_id:
            await interaction.response.send_message("You cannot rate this ticket.", ephemeral=True)
            return

        data = load_data()
        if str(self.ticket_id) in data.get("rated", {}):
            await interaction.response.send_message("You already rated this ticket.", ephemeral=True)
            return

        data.setdefault("rated", {})[str(self.ticket_id)] = True
        save_data(data)

        # Send rating log
        guild = bot.get_guild(GUILD_ID)
        rating_ch = guild.get_channel(RATING_CHANNEL_ID) if guild else None
        if isinstance(rating_ch, discord.TextChannel):
            staff_mention = f"<@{self.staff_id}>" if self.staff_id else "None"
            stars_str = "⭐" * stars
            msg = f"New Ticket Rating\n\nUser: <@{self.opener_id}>\nStaff: {staff_mention}\nRating: {stars_str}"
            await rating_ch.send(msg)

        await interaction.response.send_message("Thanks for your feedback!", ephemeral=True)
        self.stop()

    @discord.ui.button(label="⭐", style=discord.ButtonStyle.secondary)
    async def star1(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.submit_rating(interaction, 1)

    @discord.ui.button(label="⭐⭐", style=discord.ButtonStyle.secondary)
    async def star2(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.submit_rating(interaction, 2)

    @discord.ui.button(label="⭐⭐⭐", style=discord.ButtonStyle.secondary)
    async def star3(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.submit_rating(interaction, 3)

    @discord.ui.button(label="⭐⭐⭐⭐", style=discord.ButtonStyle.secondary)
    async def star4(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.submit_rating(interaction, 4)

    @discord.ui.button(label="⭐⭐⭐⭐⭐", style=discord.ButtonStyle.secondary)
    async def star5(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self.submit_rating(interaction, 5)


# =========================
# Ticket Controls View
# =========================
class TicketControlsView(discord.ui.View):
    def __init__(self, channel_id: int):
        super().__init__(timeout=None)
        self.channel_id = channel_id

    @discord.ui.button(label="Close", style=discord.ButtonStyle.danger)
    async def close_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not isinstance(interaction.user, discord.Member) or not is_staff(interaction.user):
            await interaction.response.send_message("Only staff can close tickets.", ephemeral=True)
            return

        guild = interaction.guild
        if not guild:
            await interaction.response.send_message("Guild not found.", ephemeral=True)
            return

        channel = guild.get_channel(self.channel_id)
        if not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message("Channel not found.", ephemeral=True)
            return

        data = load_data()
        t = data["tickets"].get(str(self.channel_id))
        if not t:
            await interaction.response.send_message("Ticket data not found.", ephemeral=True)
            return

        # mark closed
        closed_at = utc_now()
        t["closed_by"] = interaction.user.id
        t["closed_at"] = int(closed_at.timestamp())
        data["tickets"][str(self.channel_id)] = t

        # remove open ticket map
        opener_id = t["user_id"]
        data["open_by_user"].pop(str(opener_id), None)

        save_data(data)

        # lock user from sending
        opener = guild.get_member(opener_id)
        if opener:
            ow = channel.overwrites_for(opener)
            ow.send_messages = False
            ow.add_reactions = False
            ow.create_public_threads = False
            ow.create_private_threads = False
            await channel.set_permissions(opener, overwrite=ow)

        # log close
        log_ch = guild.get_channel(LOG_CHANNEL_ID)
        if isinstance(log_ch, discord.TextChannel):
            await log_ch.send(embed=make_embed(
                "Ticket Log",
                f"{interaction.user.mention} closed {channel.mention}",
                author_icon=None
            ))

        await interaction.response.send_message("Closed.", ephemeral=True)

        # DM summary (NO BUTTONS)
        opener_user = await bot.fetch_user(opener_id)
        claimed_by = t.get("claimed_by")
        claimed_text = f"<@{claimed_by}>" if claimed_by else "None"
        reason = t.get("reason") or "No reason"
        opened_at = datetime.fromtimestamp(int(t["opened_at"]), tz=timezone.utc)
        closed_at_dt = datetime.fromtimestamp(int(t["closed_at"]), tz=timezone.utc)

        dm_text = CLOSE_DM_TEMPLATE.format(
            opened_by=f"<@{opener_id}>",
            claimed_by=claimed_text,
            reason=reason,
            closed_by=interaction.user.mention,
            opened_at=fmt_dt(opened_at),
            closed_at=fmt_dt(closed_at_dt),
            ticket_id=t.get("ticket_id", 0),
        )
        await safe_dm(opener_user, content=dm_text)

        # Rating UI in DM
        rating_embed = discord.Embed(
            title="We value your feedback",
            description="Please rate your experience:",
            color=EMBED_COLOR
        )
        await safe_dm(opener_user, embed=rating_embed, view=RatingView(
            ticket_id=t.get("ticket_id", 0),
            opener_id=opener_id,
            staff_id=claimed_by
        ))

    @discord.ui.button(label="Unclaim", style=discord.ButtonStyle.secondary)
    async def unclaim_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not isinstance(interaction.user, discord.Member) or not is_staff(interaction.user):
            await interaction.response.send_message("Only staff can unclaim tickets.", ephemeral=True)
            return

        data = load_data()
        t = data["tickets"].get(str(self.channel_id))
        if not t:
            await interaction.response.send_message("Ticket data not found.", ephemeral=True)
            return

        if not t.get("claimed_by"):
            await interaction.response.send_message("This ticket is not claimed.", ephemeral=True)
            return

        t["claimed_by"] = None
        data["tickets"][str(self.channel_id)] = t
        save_data(data)

        await interaction.response.send_message("Unclaimed.", ephemeral=True)

        # log
        if interaction.guild:
            log_ch = interaction.guild.get_channel(LOG_CHANNEL_ID)
            if isinstance(log_ch, discord.TextChannel):
                await log_ch.send(embed=make_embed(
                    "Ticket Log",
                    f"{interaction.user.mention} unclaimed <#{self.channel_id}>",
                    author_icon=None
                ))

    @discord.ui.button(label="Options", style=discord.ButtonStyle.primary)
    async def options_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        # show claim button only for staff
        if not isinstance(interaction.user, discord.Member) or not is_staff(interaction.user):
            await interaction.response.send_message("No options available.", ephemeral=True)
            return

        await interaction.response.send_message(
            "Options:",
            view=ClaimOnlyView(channel_id=self.channel_id),
            ephemeral=True
        )


# =========================
# Ticket Panel View
# =========================
class TicketTypeSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(
                label="Support Ticket",
                description="Open a ticket for support.",
                value="Support"
            ),
            discord.SelectOption(
                label="Administrator Ticket",
                description="Open a ticket to speak to an administrator.",
                value="Administrator"
            ),
        ]
        super().__init__(
            placeholder=SELECT_PLACEHOLDER,
            min_values=1,
            max_values=1,
            options=options
        )

    async def callback(self, interaction: discord.Interaction):
        ticket_type = self.values[0]
        await interaction.response.send_modal(TicketReasonModal(ticket_type=ticket_type))


class TicketSelectView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(TicketTypeSelect())


class TicketPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Open Ticket", style=discord.ButtonStyle.success)
    async def open_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Show select menu ephemeral
        embed = make_embed("Ticket System", "Please select a type to open a ticket.", author_icon=None)
        await interaction.response.send_message(embed=embed, view=TicketSelectView(), ephemeral=True)

    @discord.ui.button(label="Some Information", style=discord.ButtonStyle.secondary)
    async def some_info(self, interaction: discord.Interaction, button: discord.ui.Button):
        # Show Arabic rules as text + select menu ephemeral
        embed = make_embed("Some Information", AR_INFO_TEXT, author_icon=None)
        await interaction.response.send_message(embed=embed, view=TicketSelectView(), ephemeral=True)

    # Keep the select menu also on the panel itself (like screenshot)
    @discord.ui.select(
        placeholder=SELECT_PLACEHOLDER,
        options=[
            discord.SelectOption(label="Support Ticket", description="Open a ticket for support.", value="Support"),
            discord.SelectOption(label="Administrator Ticket", description="Open a ticket to speak to an administrator.", value="Administrator"),
        ],
        min_values=1,
        max_values=1
    )
    async def panel_select(self, interaction: discord.Interaction, select: discord.ui.Select):
        ticket_type = select.values[0]
        await interaction.response.send_modal(TicketReasonModal(ticket_type=ticket_type))


async def send_panel(channel: discord.TextChannel):
    embed = discord.Embed(title=PANEL_TITLE, description=PANEL_DESC, color=EMBED_COLOR)
    await channel.send(embed=embed, view=TicketPanelView())


# =========================
# Slash Commands
# =========================
@bot.tree.command(name="commands", description="Show bot shortcuts/commands")
async def commands_cmd(interaction: discord.Interaction):
    e = discord.Embed(title="Bot Commands", color=EMBED_COLOR)
    e.description = (
        "Ticket System: use the panel to open a Support or Administrator ticket.\n\n"
        "**Shortcuts (type the keyword exactly):**\n"
    )
    if SHORTCUTS:
        lines = []
        for k, v in SHORTCUTS.items():
            # show short preview
            preview = v.strip().splitlines()[0]
            if len(preview) > 60:
                preview = preview[:60] + "..."
            lines.append(f"• `{k}` → {preview}")
        e.description += "\n".join(lines)
    else:
        e.description += "No shortcuts configured."
    await interaction.response.send_message(embed=e, ephemeral=True)

@bot.tree.command(name="create", description="Send the ticket panel in the panel channel (admin only)")
async def create_cmd(interaction: discord.Interaction):
    if not isinstance(interaction.user, discord.Member) or not has_manage_guild(interaction.user):
        await interaction.response.send_message("You don't have permission.", ephemeral=True)
        return
    ch = interaction.guild.get_channel(PANEL_CHANNEL_ID) if interaction.guild else None
    if not isinstance(ch, discord.TextChannel):
        await interaction.response.send_message("Panel channel not found.", ephemeral=True)
        return
    await send_panel(ch)
    await interaction.response.send_message("Panel sent.", ephemeral=True)


# =========================
# Events
# =========================
@bot.event
async def on_ready():
    # Sync commands to the guild for fast updates
    try:
        guild = discord.Object(id=GUILD_ID)
        bot.tree.copy_global_to(guild=guild)
        await bot.tree.sync(guild=guild)
    except Exception as e:
        print("Command sync error:", e)

    # Register persistent views
    bot.add_view(TicketPanelView())  # panel
    # controls are created per ticket, so not persistent here
    print(f"Logged in as {bot.user} (ID: {bot.user.id})")


@bot.event
async def on_message(message: discord.Message):
    # Always allow commands processing
    await bot.process_commands(message)

    if message.author.bot:
        return
    if message.guild is None:
        return

    content = (message.content or "").strip()
    if not content:
        return

    # Ignore shortcuts inside ticket channels if enabled
    if IGNORE_SHORTCUTS_IN_TICKETS:
        data = load_data()
        if str(message.channel.id) in data.get("tickets", {}):
            return

    # Exact match shortcuts
    if content in SHORTCUTS:
        await message.reply(SHORTCUTS[content], mention_author=False)


# =========================
# Run
# =========================
def main():
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        raise RuntimeError("Missing DISCORD_TOKEN env var.")
    bot.run(token)

if __name__ == "__main__":
    main()