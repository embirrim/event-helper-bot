import discord
from discord import app_commands, ForumChannel, TextChannel
from discord.ext import commands
from main import GUILD_ID
import dateparser
import json
from datetime import datetime
from pathlib import Path
import io

class MessageSummarizer(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="export_messages", description="Export messages from a channel or categories since a certain time.")
    @app_commands.guilds(GUILD_ID)
    @app_commands.checks.has_any_role("Event IT", "Bot")
    async def export_messages(self, interaction: discord.Interaction, since: str, ids: str = None):
        await interaction.response.defer(ephemeral=True)

        if ids is None:
            channel = interaction.channel
        else:
            channel = self.bot.get_channel(int(ids))

        since_time = self.parse_since(since)

        if since_time is None:
            await interaction.followup.send("Could not parse the `since` timestamp. Please provide a valid date/time.")
            return

        try:
            messages = []

            if isinstance(channel, ForumChannel):
                messages = await self.forum_message_exporter(channel, since_time)
            elif isinstance(channel, TextChannel):
                messages = await self.message_exporter(channel, since_time)
            elif isinstance(channel, discord.CategoryChannel):
                for chnl in channel.channels:
                    if isinstance(chnl, TextChannel):
                        messages.extend(await self.message_exporter(chnl, since_time))
                    elif isinstance(chnl, ForumChannel):
                        messages.extend(await self.forum_message_exporter(chnl, since_time))

            output_dir = Path("exports") / datetime.now().isoformat().replace(":", "-")
            output_dir.mkdir(parents=True, exist_ok=True)
            output_path = output_dir / "messages.json"
            json_content = json.dumps(messages, indent=2)
            output_path.write_text(json_content, encoding="utf-8")
            output_file = io.BytesIO(json_content.encode("utf-8"))
            await interaction.followup.send(
                "Export complete.",
                file=discord.File(output_file, filename="messages.json"),
                ephemeral=True,
            )
        except Exception as e:
            await interaction.followup.send(f"Error occurred while exporting messages: {e}")

    async def message_exporter(self, channel: discord.TextChannel | discord.Thread, since_time):
        messages = []
        try:
            async for message in channel.history(after=since_time):
                messages.append({
                    "id": message.id,
                    "author": str(message.author),
                    "author_id": message.author.id,
                    "content": message.content,
                    "created_at": message.created_at.isoformat(),
                    "channel": channel.name,
                    "channel_id": channel.id,
                    "category_id": channel.category_id if hasattr(channel, 'category_id') else None,
                })
        except Exception as e:
            print(f"Error occurred while summarizing messages: {e}")
        return messages

    async def forum_message_exporter(self, channel: discord.ForumChannel, since_time):
        threads = channel.threads
        async for thread in channel.archived_threads():
            threads.append(thread)

        messages = []
        for thread in threads:
            messages.extend(await self.message_exporter(thread, since_time))
        return messages

    @staticmethod
    def parse_since(since: str):
        return dateparser.parse(
            since,
            settings={'TIMEZONE': 'UTC', 'RETURN_AS_TIMEZONE_AWARE': True},
        )

async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(MessageSummarizer(bot))