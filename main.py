import json
import random
import sys
from dataclasses import dataclass, asdict
from pathlib import Path

import pygame

pygame.init()
pygame.display.set_caption("FOUR EMPIRES")
WIDTH, HEIGHT = 1180, 800
screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.RESIZABLE)
clock = pygame.time.Clock()
FONT = pygame.font.SysFont("segoeui", 17)
SMALL = pygame.font.SysFont("segoeui", 13)
LARGE = pygame.font.SysFont("segoeui", 25, bold=True)
TITLE = pygame.font.SysFont("segoeui", 34, bold=True)

TEAMS = ("Green", "Red", "Blue", "Purple")
TEAM_NAMES = {"Green": "Зелёная", "Red": "Красная", "Blue": "Синяя", "Purple": "Фиолетовая"}
TEAM_COLORS = {"Green": (65, 190, 112), "Red": (220, 80, 85),
               "Blue": (75, 135, 225), "Purple": (165, 100, 210)}
AI_STYLE = {"Red": "attack", "Blue": "guard", "Purple": "random"}
RESOURCES = ("wood", "stone", "metal", "food", "energy", "science")
RESOURCE_NAMES = {"wood": "Дерево", "stone": "Камень", "metal": "Металл",
                  "food": "Еда", "energy": "Энергия", "science": "Наука"}
UNIT_DATA = {
    "Король": (32, 3, 1, "К"), "Страж": (20, 5, 2, "С"),
    "Воин": (16, 6, 2, "В"), "Маг": (13, 7, 3, "М"),
    "Дракон": (27, 9, 3, "Д"), "Робот": (23, 7, 2, "Р"),
    "Динозавр": (29, 8, 3, "Т"),
}
BUILDINGS = {
    "Ферма": ({"wood": 12, "stone": 4}, "food", 5),
    "Лесопилка": ({"wood": 8, "stone": 5}, "wood", 4),
    "Карьер": ({"wood": 8, "stone": 8}, "stone", 4),
    "Шахта": ({"wood": 10, "stone": 10}, "metal", 3),
    "Лаборатория": ({"wood": 14, "stone": 10, "metal": 4}, "science", 3),
    "Электростанция": ({"wood": 12, "stone": 12, "metal": 6}, "energy", 4),
    "Бараки": ({"wood": 18, "stone": 12, "metal": 4}, None, 0),
    "Стена": ({"stone": 8}, None, 0),
    "Космопорт": ({"wood": 25, "stone": 25, "metal": 30, "energy": 15}, None, 0),
}
STARTS = {"Green": (0, 9), "Red": (9, 0), "Blue": (0, 0), "Purple": (9, 9)}
TILE, BOARD_X, BOARD_Y = 58, 24, 126
PANEL_X = 630


@dataclass
class Unit:
    team: str
    kind: str
    x: int
    y: int
    hp: int = 0
    moved: bool = False

    def __post_init__(self):
        if not self.hp:
            self.hp = UNIT_DATA[self.kind][0]

    @property
    def attack(self):
        return UNIT_DATA[self.kind][1]

    @property
    def move(self):
        return UNIT_DATA[self.kind][2]


class Empire:
    def __init__(self):
        self.resources = dict(wood=35, stone=35, metal=20, food=35, energy=15, science=0)
        self.buildings = []
        self.alive = True


class Game:
    def __init__(self):
        self.units = []
        self.empires = {t: Empire() for t in TEAMS}
        self.turn = 1
        self.selected = None
        self.build_mode = None
        self.allies = set()
        self.logs = ["Добро пожаловать в FOUR EMPIRES!", "Зелёная империя — под твоим управлением."]
        self.effects = []
        self.space_mode = False
        self.space_target = (7, 5)
        self.space_ships = []
        self.meteor_mode = False
        self.heal_mode = False
        self.spawn()

    def spawn(self):
        for team, (cx, cy) in STARTS.items():
            sx = 1 if cx == 0 else -1
            sy = 1 if cy == 0 else -1
            spots = [(cx, cy), (cx+sx, cy), (cx, cy+sy),
                     (cx+sx, cy+sy), (cx+2*sx, cy), (cx, cy+2*sy)]
            for (x, y), kind in zip(spots, ("Король", "Страж", "Воин", "Маг", "Дракон", "Робот")):
                if 0 <= x < 10 and 0 <= y < 10:
                    self.units.append(Unit(team, kind, x, y))

    def log(self, message):
        self.logs.append(message)
        self.logs = self.logs[-5:]

    def unit_at(self, x, y):
        return next((u for u in self.units if (u.x, u.y) == (x, y)), None)

    def is_ally(self, a, b):
        return a == b or frozenset((a, b)) in self.allies

    def king(self, team):
        return next((u for u in self.units if u.team == team and u.kind == "Король"), None)

    def owned(self, team):
        return {(u.x, u.y) for u in self.units if u.team == team} | {
            (x, y) for x, y, _ in self.empires[team].buildings}

    def adjacent_owned(self, team, x, y):
        return any(abs(x-a) + abs(y-b) <= 1 for a, b in self.owned(team))

    def can_afford(self, team, cost):
        return all(self.empires[team].resources[k] >= v for k, v in cost.items())

    def pay(self, team, cost):
        for k, v in cost.items():
            self.empires[team].resources[k] -= v

    def build(self, name, x, y, team="Green"):
        occupied = self.unit_at(x, y) or any(
            (bx, by) == (x, y) for e in self.empires.values() for bx, by, _ in e.buildings)
        if occupied or not self.adjacent_owned(team, x, y):
            self.log("Строй рядом со своей территорией на свободной клетке.")
            return
        cost = BUILDINGS[name][0]
        if not self.can_afford(team, cost):
            self.log("Не хватает ресурсов.")
            return
        self.pay(team, cost)
        self.empires[team].buildings.append((x, y, name))
        self.log(f"Построено: {name}.")
        self.build_mode = None

    def move_or_attack(self, x, y):
        if not self.selected:
            u = self.unit_at(x, y)
            if u and u.team == "Green":
                self.selected = u
            return
        u = self.selected
        target = self.unit_at(x, y)
        if target and target.team == "Green":
            self.selected = target
            return
        if target and not self.is_ally("Green", target.team):
            if not u.moved and abs(u.x-x) + abs(u.y-y) <= 1:
                target.hp -= u.attack
                u.moved = True
                self.effects.append({"kind": "hit", "x": x, "y": y, "t": 0})
                self.log(f"{u.kind} атакует {target.kind}: -{u.attack} HP")
                if target.hp <= 0:
                    self.units.remove(target)
                    self.log(f"Фигура империи {TEAM_NAMES[target.team]} выбыла.")
                    if not any(v.team == target.team for v in self.units):
                        self.empires[target.team].alive = False
                        self.log(f"{TEAM_NAMES[target.team]} империя выбыла из игры!")
                self.selected = None
            return
        if not target and not u.moved and abs(u.x-x)+abs(u.y-y) <= u.move:
            u.x, u.y = x, y
            u.moved = True
            self.selected = None

    def meteor(self, x, y):
        target = self.unit_at(x, y)
        if target and target.kind == "Король":
            self.log("Метеорит не может атаковать короля.")
            return
        if target and self.is_ally("Green", target.team):
            self.log("Нельзя атаковать союзника.")
            return
        cost = {"energy": 12, "science": 4}
        if not self.can_afford("Green", cost):
            self.log("Нужно 12 энергии и 4 науки.")
            return
        self.pay("Green", cost)
        self.effects.append({"kind": "meteor", "x": x, "y": y, "t": 0})
        self.log("Метеорит летит к цели!")

    def heal_king(self, team):
        if team != "Green" and not self.is_ally("Green", team):
            self.log("Лечить можно только своего или союзного короля.")
            return
        k = self.king(team)
        if not k:
            self.log("Король этой империи не найден.")
            return
        if not self.can_afford("Green", {"food": 8, "energy": 5}):
            self.log("Для лечения нужно 8 еды и 5 энергии.")
            return
        self.pay("Green", {"food": 8, "energy": 5})
        healed = min(12, UNIT_DATA["Король"][0] - k.hp)
        k.hp += healed
        self.log(f"Король империи {TEAM_NAMES[team]} восстановил {healed} HP.")

    def alliance(self, team):
        key = frozenset(("Green", team))
        if key in self.allies:
            self.allies.remove(key)
            self.log(f"Союз с {TEAM_NAMES[team]} расторгнут.")
        else:
            self.allies.add(key)
            self.log(f"Союз заключён: {TEAM_NAMES[team]} империя.")

    def income(self, team):
        e = self.empires[team]
        for _, _, name in e.buildings:
            _, resource, amount = BUILDINGS[name]
            if resource:
                e.resources[resource] += amount
        e.resources["food"] += 2
        e.resources["science"] += 1

    def ai_turn(self, team):
        enemies = [u for u in self.units if not self.is_ally(team, u.team)]
        for unit in list(u for u in self.units if u.team == team):
            if unit not in self.units:
                continue
            targets = [v for v in enemies if v in self.units]
            if not targets:
                break
            targets.sort(key=lambda v: abs(v.x-unit.x)+abs(v.y-unit.y))
            target = targets[0]
            distance = abs(target.x-unit.x)+abs(target.y-unit.y)
            if distance <= 1:
                target.hp -= unit.attack
                if target.hp <= 0 and target in self.units:
                    self.units.remove(target)
                    self.log(f"ИИ {TEAM_NAMES[team]} захватил клетку.")
                    if not any(v.team == target.team for v in self.units):
                        self.empires[target.team].alive = False
                continue
            if unit.kind == "Король" and AI_STYLE[team] == "guard":
                continue
            candidates = []
            for dx in range(-unit.move, unit.move+1):
                for dy in range(-unit.move, unit.move+1):
                    nx, ny = unit.x+dx, unit.y+dy
                    if 0 <= nx < 10 and 0 <= ny < 10 and abs(dx)+abs(dy) <= unit.move and not self.unit_at(nx, ny):
                        candidates.append((nx, ny))
            if candidates:
                if AI_STYLE[team] == "random":
                    unit.x, unit.y = random.choice(candidates)
                else:
                    unit.x, unit.y = min(candidates, key=lambda p: abs(p[0]-target.x)+abs(p[1]-target.y))
        if random.random() < .55:
            places = [(x, y) for x in range(10) for y in range(10)
                      if not self.unit_at(x, y)
                      and not any((bx, by) == (x, y) for e in self.empires.values() for bx, by, _ in e.buildings)
                      and self.adjacent_owned(team, x, y)]
            if places:
                name = random.choice(("Ферма", "Лесопилка", "Карьер"))
                cost = BUILDINGS[name][0]
                if self.can_afford(team, cost):
                    self.pay(team, cost)
                    x, y = random.choice(places)
                    self.empires[team].buildings.append((x, y, name))

    def end_turn(self):
        self.selected = None
        self.build_mode = None
        self.income("Green")
        for u in self.units:
            if u.team == "Green":
                u.moved = False
        for team in ("Red", "Blue", "Purple"):
            if self.empires[team].alive:
                self.income(team)
                self.ai_turn(team)
                for u in self.units:
                    if u.team == team:
                        u.moved = False
        self.turn += 1
        self.log(f"Начался ход {self.turn}.")

    def launch_space(self):
        if not any(b[2] == "Космопорт" for b in self.empires["Green"].buildings):
            self.log("Сначала построй Космопорт.")
            return
        cost = {"metal": 25, "energy": 25, "science": 15}
        if not self.can_afford("Green", cost):
            self.log("Нужно 25 металла, 25 энергии и 15 науки.")
            return
        self.pay("Green", cost)
        self.space_mode = True
        self.space_ships = [(2, 5, "Крейсер"), (1, 4, "Разведчик")]
        self.log("Космическая экспедиция стартовала!")

    def space_click(self, x, y):
        if (x, y) == self.space_target:
            self.empires["Green"].resources["metal"] += 20
            self.empires["Green"].resources["science"] += 15
            self.space_mode = False
            self.log("Миссия завершена: +20 металла, +15 науки.")


game = Game()


def draw_text(text, x, y, font=FONT, color=(230, 235, 245)):
    screen.blit(font.render(str(text), True, color), (x, y))


def draw_button(rect, label, active=True):
    color = (47, 67, 91) if active else (38, 43, 52)
    pygame.draw.rect(screen, color, rect, border_radius=7)
    pygame.draw.rect(screen, (83, 112, 143), rect, 1, border_radius=7)
    img = SMALL.render(label, True, (240, 245, 250) if active else (125, 130, 138))
    screen.blit(img, (rect.centerx-img.get_width()//2, rect.centery-img.get_height()//2))


def draw_board():
    pygame.draw.rect(screen, (25, 34, 48), (BOARD_X-5, BOARD_Y-5, TILE*10+10, TILE*10+10), border_radius=9)
    for y in range(10):
        for x in range(10):
            rect = pygame.Rect(BOARD_X+x*TILE, BOARD_Y+y*TILE, TILE-2, TILE-2)
            pygame.draw.rect(screen, (39, 51, 67) if (x+y)%2 == 0 else (32, 43, 58), rect, border_radius=4)
            for team in TEAMS:
                if (x, y) in game.owned(team):
                    tint = tuple(int(c*.22) for c in TEAM_COLORS[team])
                    pygame.draw.rect(screen, tint, rect, border_radius=4)
            if game.build_mode and game.adjacent_owned("Green", x, y):
                pygame.draw.rect(screen, (220, 190, 85), rect, 2, border_radius=4)
            if game.selected and (x, y) == (game.selected.x, game.selected.y):
                pygame.draw.rect(screen, (255, 235, 125), rect, 3, border_radius=4)
            building = next(((t, n) for t in TEAMS for bx, by, n in game.empires[t].buildings if (bx, by)==(x, y)), None)
            if building:
                team, name = building
                pygame.draw.rect(screen, TEAM_COLORS[team], (rect.x+15, rect.y+13, 27, 27), border_radius=5)
                draw_text(name[:1], rect.x+22, rect.y+16, SMALL, (255,255,255))
            unit = game.unit_at(x, y)
            if unit:
                center = rect.center
                pygame.draw.circle(screen, TEAM_COLORS[unit.team], center, 21)
                pygame.draw.circle(screen, (15, 20, 28), center, 21, 2)
                glyph = LARGE.render(UNIT_DATA[unit.kind][3], True, (255, 235, 165) if unit.kind=="Король" else (255,255,255))
                screen.blit(glyph, (center[0]-glyph.get_width()//2, center[1]-glyph.get_height()//2-2))
                pygame.draw.rect(screen, (25,25,30), (rect.x+7, rect.bottom-7, rect.w-14, 4))
                ratio = max(0, unit.hp / UNIT_DATA[unit.kind][0])
                pygame.draw.rect(screen, (90, 220, 125), (rect.x+7, rect.bottom-7, int((rect.w-14)*ratio), 4))


def draw_space():
    shade = pygame.Surface((screen.get_width(), screen.get_height()), pygame.SRCALPHA)
    shade.fill((5, 8, 22, 245))
    screen.blit(shade, (0, 0))
    draw_text("КОСМИЧЕСКАЯ ЭКСПЕДИЦИЯ", 310, 65, TITLE, (180, 205, 255))
    for y in range(10):
        for x in range(10):
            r = pygame.Rect(BOARD_X+x*TILE, BOARD_Y+y*TILE, TILE-2, TILE-2)
            pygame.draw.rect(screen, (17, 28, 57), r, border_radius=4)
            if random.random() < .012:
                pygame.draw.circle(screen, (180, 195, 235), r.center, 1)
    tx, ty = game.space_target
    pygame.draw.circle(screen, (245, 185, 90), (BOARD_X+tx*TILE+28, BOARD_Y+ty*TILE+28), 21, 3)
    for x, y, name in game.space_ships:
        pygame.draw.circle(screen, (95, 195, 230), (BOARD_X+x*TILE+28, BOARD_Y+y*TILE+28), 17)
        draw_text(name[0], BOARD_X+x*TILE+20, BOARD_Y+y*TILE+17, LARGE)
    draw_text("Нажми на выделенный сектор, чтобы завершить исследование.", 250, 735, FONT)
    draw_button(pygame.Rect(850, 735, 190, 42), "Вернуться на Землю")


def render():
    global screen
    screen.fill((14, 19, 29))
    pygame.draw.rect(screen, (22, 30, 44), (0, 0, screen.get_width(), 96))
    draw_text("FOUR EMPIRES", 23, 13, TITLE, (240, 245, 255))
    draw_text(f"ХОД {game.turn} • ТВОЯ ИМПЕРИЯ", 27, 59, SMALL, (160, 180, 205))
    res = game.empires["Green"].resources
    for i, key in enumerate(RESOURCES):
        x = 285 + i*137
        draw_text(RESOURCE_NAMES[key], x, 17, SMALL, (155, 175, 200))
        draw_text(res[key], x, 42, LARGE, (230, 240, 255))
    draw_board()
    panel_w = screen.get_width()-PANEL_X-18
    pygame.draw.rect(screen, (22, 30, 44), (PANEL_X, 112, panel_w, 630), border_radius=12)
    draw_text("УПРАВЛЕНИЕ", PANEL_X+16, 126, LARGE)
    if game.selected:
        u = game.selected
        draw_text(f"{u.kind} • {TEAM_NAMES[u.team]}", PANEL_X+16, 164, FONT, TEAM_COLORS[u.team])
        draw_text(f"HP {u.hp}/{UNIT_DATA[u.kind][0]}   Атака {u.attack}   Движение {u.move}", PANEL_X+16, 190, SMALL)
        draw_text("Кликни по клетке для движения или атаки.", PANEL_X+16, 212, SMALL, (165,185,210))
    elif game.build_mode:
        draw_text(f"Режим строительства: {game.build_mode}", PANEL_X+16, 165, FONT, (240,215,120))
        draw_text("Выбери свободную клетку рядом со своей территорией.", PANEL_X+16, 192, SMALL)
    else:
        draw_text("Выбери свою фигуру на поле.", PANEL_X+16, 166)
        draw_text("Развивай экономику, расширяй границы и побеждай ИИ.", PANEL_X+16, 194, SMALL)
    draw_text("ПОСТРОЙКИ", PANEL_X+16, 235, LARGE)
    names = list(BUILDINGS)
    for i, name in enumerate(names):
        col, row = i%2, i//2
        cost = BUILDINGS[name][0]
        cost_text = " ".join(f"{k[:2]}:{v}" for k,v in cost.items())
        draw_button(pygame.Rect(PANEL_X+14+col*250, 270+row*40, 238, 34), f"{name} ({cost_text})",
                    game.can_afford("Green", cost))
    draw_button(pygame.Rect(PANEL_X+14, 475, 238, 37), "Метеорит: выбрать цель")
    draw_button(pygame.Rect(PANEL_X+264, 475, 238, 37), "Лечить своего короля")
    draw_text("ДИПЛОМАТИЯ", PANEL_X+16, 526, LARGE)
    for i, team in enumerate(("Red", "Blue", "Purple")):
        label = ("Союз: " if frozenset(("Green",team)) in game.allies else "Предложить: ")+TEAM_NAMES[team]
        draw_button(pygame.Rect(PANEL_X+14+i*168, 563, 158, 34), label)
    draw_button(pygame.Rect(PANEL_X+14, 612, 238, 42), "Космическая экспедиция")
    draw_button(pygame.Rect(PANEL_X+264, 612, 238, 42), "ЗАВЕРШИТЬ ХОД")
    pygame.draw.rect(screen, (22,30,44), (20, 755, screen.get_width()-40, 36), border_radius=7)
    draw_text("ЖУРНАЛ  •  " + " | ".join(game.logs[-2:])[:130], 31, 764, SMALL)
    if game.space_mode:
        draw_space()
    for fx in game.effects:
        if fx["kind"] == "meteor":
            px, py = BOARD_X+fx["x"]*TILE+28, BOARD_Y+fx["y"]*TILE+28
            fall_y = py-240+min(240, fx["t"]*210)
            pygame.draw.line(screen, (255, 165, 75), (px-16, fall_y-28), (px, fall_y), 5)
            pygame.draw.circle(screen, (255, 220, 130), (px, int(fall_y)), 9)
            if fx["t"] > 1.05:
                pygame.draw.circle(screen, (255, 130, 65), (px, py), int(18+(fx["t"]-1.05)*35), 3)
        else:
            px, py = BOARD_X+fx["x"]*TILE+28, BOARD_Y+fx["y"]*TILE+28
            pygame.draw.circle(screen, (255,220,100), (px,py), int(12+fx["t"]*35), 2)
    pygame.display.flip()


def click(pos):
    x, y = pos
    if game.space_mode:
        if 850 <= x <= 1040 and y >= 735:
            game.space_mode = False
            return
        gx, gy = (x-BOARD_X)//TILE, (y-BOARD_Y)//TILE
        if 0 <= gx < 10 and 0 <= gy < 10:
            game.space_click(gx, gy)
        return
    if x >= PANEL_X:
        if 270 <= y < 470:
            idx = (y-270)//40*2 + (0 if x < PANEL_X+250 else 1)
            if idx < len(BUILDINGS):
                name = list(BUILDINGS)[idx]
                if game.can_afford("Green", BUILDINGS[name][0]):
                    game.build_mode = name
                    game.selected = None
                else:
                    game.log("Недостаточно ресурсов.")
            return
        if 475 <= y <= 515:
            if x < PANEL_X+255:
                game.meteor_mode = True
                game.selected = None
                game.log("Выбери цель для метеорита. Король защищён.")
            else:
                game.heal_mode = True
                game.selected = None
                game.log("Выбери своего или союзного короля на карте.")
            return
        if 563 <= y <= 600:
            i = min(2, max(0, (x-(PANEL_X+14))//168))
            game.alliance(("Red", "Blue", "Purple")[i])
            return
        if 612 <= y <= 660:
            if x < PANEL_X+255:
                game.launch_space()
            else:
                game.end_turn()
            return
    gx, gy = (x-BOARD_X)//TILE, (y-BOARD_Y)//TILE
    if not (0 <= gx < 10 and 0 <= gy < 10):
        return
    if game.meteor_mode:
        game.meteor(gx, gy)
        game.meteor_mode = False
    elif game.heal_mode:
        target = game.unit_at(gx, gy)
        if target and target.kind == "Король":
            game.heal_king(target.team)
        else:
            game.log("Цель лечения — только король.")
        game.heal_mode = False
    elif game.build_mode:
        game.build(game.build_mode, gx, gy)
    else:
        game.move_or_attack(gx, gy)


def main():
    global screen
    running = True
    while running:
        dt = clock.tick(60)/1000
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.VIDEORESIZE:
                screen = pygame.display.set_mode((max(1050,event.w), max(780,event.h)), pygame.RESIZABLE)
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                click(event.pos)
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    game.selected = None
                    game.build_mode = None
                    game.meteor_mode = False
                    game.heal_mode = False
                    game.space_mode = False
                elif event.key == pygame.K_RETURN:
                    game.end_turn()
        for fx in list(game.effects):
            fx["t"] += dt
            if fx["kind"] == "meteor" and fx["t"] >= 1.3:
                target = game.unit_at(fx["x"], fx["y"])
                if target and target.kind != "Король" and not game.is_ally("Green", target.team):
                    target.hp -= 18
                    if target.hp <= 0:
                        game.units.remove(target)
                        if not any(u.team == target.team for u in game.units):
                            game.empires[target.team].alive = False
                game.effects.remove(fx)
            elif fx["kind"] == "hit" and fx["t"] > .5:
                game.effects.remove(fx)
        render()
    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()
