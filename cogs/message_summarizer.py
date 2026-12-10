import discord
import emoji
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
    @app_commands.describe(ids="Comma-separated channel/category IDs. Defaults to the current channel.")
    async def export_messages(self, interaction: discord.Interaction, since: str, ids: str | None = None, save: bool = False):
        await interaction.response.defer(ephemeral=True)

        if ids is None:
            channels = [interaction.channel]
        else:
            channel_ids = [channel_id.strip() for channel_id in ids.split(",")]
            if not all(channel_ids):
                await interaction.followup.send("Please provide channel/category IDs separated by commas.")
                return

            try:
                channels = []
                for channel_id in channel_ids:
                    channel = self.bot.get_channel(int(channel_id))
                    if channel is None:
                        await interaction.followup.send(f"Could not find channel/category with ID `{channel_id}`.")
                        return
                    channels.append(channel)
            except ValueError:
                await interaction.followup.send("Channel/category IDs must be numbers separated by commas.")
                return

        since_time = self.parse_since(since)

        if since_time is None:
            await interaction.followup.send("Could not parse the `since` timestamp. Please provide a valid date/time.")
            return

        try:
            messages = []

            for channel in channels:
                if isinstance(channel, ForumChannel):
                    messages.extend(await self.thread_message_exporter(channel, since_time))
                elif isinstance(channel, (discord.Thread, TextChannel)):
                    messages.extend(await self.message_exporter(channel, since_time))
                elif isinstance(channel, discord.CategoryChannel):
                    for chnl in channel.channels:
                        if isinstance(chnl, TextChannel):
                            messages.extend(await self.message_exporter(chnl, since_time))
                            messages.extend(await self.thread_message_exporter(chnl, since_time))
                        elif isinstance(chnl, ForumChannel):
                            messages.extend(await self.thread_message_exporter(chnl, since_time))


            json_content = json.dumps(messages, indent=2, ensure_ascii=False)
            output_file = io.BytesIO(json_content.encode("utf-8"))
            await interaction.followup.send(
                "Export complete.",
                file=discord.File(output_file, filename="messages.json"),
                ephemeral=True,
            )

            if save:
                channel_ids = "-".join(str(channel.id) for channel in channels)
                output_dir = Path("exports") / channel_ids
                output_dir.mkdir(parents=True, exist_ok=True)
                output_path = output_dir / f"{datetime.now().isoformat().replace(':', '-').replace(' ', '_')}.json"
                output_path.write_text(json_content, encoding="utf-8")

        except Exception as e:
            await interaction.followup.send(f"Error occurred while exporting messages: {e}")

    async def message_exporter(self, channel: discord.TextChannel | discord.Thread, since_time):
        messages = []
        try:
            async for message in channel.history(limit=None, after=since_time):
                messages.append({
                    "id": message.id,
                    "author": str(message.author),
                    "author_id": message.author.id,
                    "content": emoji.demojize(message.content),
                    "created_at": message.created_at.isoformat(),
                    "channel": channel.name,
                    "channel_id": channel.id,
                    "category_id": channel.category_id if hasattr(channel, 'category_id') else None,
                })
        except Exception as e:
            print(f"Error occurred while summarizing messages: {e}")
        return messages

    async def thread_message_exporter(self, channel: ForumChannel | TextChannel, since_time):
        threads = list(channel.threads)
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