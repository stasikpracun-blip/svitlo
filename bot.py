import asyncio
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import config
import schedule

if sys.argv[1:] == ["test"]:  # перевірка джерела без Discord
    sys.stdout.reconfigure(encoding="utf-8")
    data = schedule.fetch(config.DATA_URL)
    for date in (schedule.today(), schedule.tomorrow()):
        print(schedule.message(data, config.GROUP, date), "\n")
    sys.exit()

import discord
from discord import app_commands
from discord.ext import tasks

STATE_FILE = Path(__file__).with_name("state.json")
# {"id каналу": {"group": "1.1", "seen": {"2026-12-08": [...]}, "changed": "..."}}
state = json.loads(STATE_FILE.read_text("utf-8")) if STATE_FILE.exists() else {}
GROUPS = [app_commands.Choice(name=f"{a}.{b}", value=f"{a}.{b}")
          for a in range(1, 7) for b in (1, 2)]


def save():
    temp = STATE_FILE.with_suffix(".tmp")
    temp.write_text(json.dumps(state), "utf-8")
    os.replace(temp, STATE_FILE)


def snapshot(data, group):
    found = {}
    for date in (schedule.today(), schedule.tomorrow()):
        slots = schedule.day(data, group, date)
        if slots is not None:
            found[date.isoformat()] = slots
    return found


async def load():
    return await asyncio.to_thread(schedule.fetch, config.DATA_URL)


class Bot(discord.Client):
    def __init__(self):
        super().__init__(intents=discord.Intents.default())
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self):
        await self.tree.sync()
        check.start()


bot = Bot()


@bot.tree.command(name="svitlo", description="Графік відключень")
@app_commands.describe(cherga="Твоя черга", den="Який день")
@app_commands.choices(cherga=GROUPS, den=[
    app_commands.Choice(name="сьогодні", value="today"),
    app_commands.Choice(name="завтра", value="tomorrow")])
async def svitlo(interaction: discord.Interaction, cherga: str, den: str = "today"):
    await interaction.response.defer()
    try:
        date = schedule.today() if den == "today" else schedule.tomorrow()
        await interaction.followup.send(schedule.message(await load(), cherga, date))
    except Exception as e:
        print("Помилка:", e)
        await interaction.followup.send("Не вдалося отримати графік, спробуй пізніше.")


@bot.tree.command(name="zmina", description="Коли графік змінювався востаннє")
async def zmina(interaction: discord.Interaction):
    await interaction.response.defer()
    try:
        data = await load()
    except Exception as e:
        print("Помилка:", e)
        await interaction.followup.send("Не вдалося отримати графік.")
        return
    sub = state.get(str(interaction.channel_id), {})
    await interaction.followup.send(
        "".join(f"Графік на {d[8:]}.{d[5:7]} станом на: {v['update']}\n"
                  for d, v in sorted(data.items()))
        +
        f"Остання зміна черги цього каналу: {sub.get('changed', 'ще не було')}")


@bot.tree.command(name="pidpysaty", description="Повідомляти в цьому каналі про зміни")
@app_commands.choices(cherga=GROUPS)
@app_commands.default_permissions(manage_channels=True)
async def pidpysaty(interaction: discord.Interaction, cherga: str):
    await interaction.response.defer()
    try:
        seen = snapshot(await load(), cherga)
    except Exception as e:
        print("Помилка:", e)
        await interaction.followup.send("Не вдалося отримати графік, підписку не створено.")
        return
    state[str(interaction.channel_id)] = {"group": cherga, "seen": seen}
    save()
    await interaction.followup.send(f"Готово, стежу за чергою {cherga}.")


@bot.tree.command(name="vidpysaty", description="Вимкнути повідомлення в цьому каналі")
@app_commands.default_permissions(manage_channels=True)
async def vidpysaty(interaction: discord.Interaction):
    state.pop(str(interaction.channel_id), None)
    save()
    await interaction.response.send_message("Повідомлення вимкнено.")


@tasks.loop(minutes=config.CHECK_MINUTES)
async def check():
    try:
        data = await load()
    except Exception as e:
        print("Не вдалося перевірити:", e)
        return
    for channel_id, sub in list(state.items()):
        try:
            new = snapshot(data, sub["group"])
            changed = [d for d, slots in new.items() if sub["seen"].get(d) != slots]
            if not changed:
                continue
            channel = bot.get_channel(int(channel_id)) or await bot.fetch_channel(int(channel_id))
            for d in changed:
                title = "🔄 Графік змінився" if d in sub["seen"] else "🆕 З'явився графік"
                date = datetime.fromisoformat(d).date()
                await channel.send(f"{title}\n{schedule.message(data, sub['group'], date)}")
            sub["seen"] = new
            sub["changed"] = datetime.now().strftime("%d.%m %H:%M")
            save()
        except Exception as e:
            print(f"Канал {channel_id}:", e)


@check.before_loop
async def before_check():
    await bot.wait_until_ready()


bot.run(config.TOKEN)
