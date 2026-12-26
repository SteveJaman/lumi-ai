"""More little drawings known by heart, in the words of _drawing_art.py: the everyday things that were still missing there."""


def _person(shirt: str, pants: str, hat: str = "", more: str = "", arms: str = "") -> str:
    """Somebody standing in the middle of the sheet, with what makes them who they are."""
    return "\n".join(x for x in (f"""circle 50 20 9 fill tan
rect 41 29 18 21 fill {shirt}""", arms or f"line 42 32 31 45 {shirt} 4\nline 58 32 69 45 {shirt} 4", f"""rect 42 50 7 18 fill {pants}
rect 51 50 7 18 fill {pants}
circle 47 19 1.2 fill black
circle 53 19 1.2 fill black
arc 50 21 4 200 340""", hat, more) if x)


MORE = {
    # ---- animals ----
    "mouse": """ellipse 52 48 22 14 fill gray
circle 28 42 10 fill gray
circle 24 29 7 fill gray
circle 24 29 4 fill pink
circle 37 29 7 fill gray
circle 37 29 4 fill pink
circle 25 41 1.5 fill black
circle 18 45 2 fill pink
curve 73 50 84 56 88 44 96 48 pink 2
line 18 47 8 44
line 18 48 8 51
ellipse 42 62 5 2 fill pink
ellipse 62 62 5 2 fill pink""",
    "cow": """rect 28 28 42 22 fill white
ellipse 40 36 7 5 fill black
ellipse 60 42 6 5 fill black
rect 30 50 5 16 fill white
rect 39 50 5 16 fill white
rect 55 50 5 16 fill white
rect 64 50 5 16 fill white
ellipse 50 51 6 4 fill pink
ellipse 20 28 10 11 fill white
ellipse 18 35 8 5 fill pink
circle 15 35 1 fill black
circle 21 35 1 fill black
circle 16 25 1.4 fill black
circle 24 25 1.4 fill black
curve 14 18 9 14 11 9 gray 2
curve 26 18 31 14 29 9 gray 2
curve 70 30 78 38 76 52 black 1
circle 76 53 2 fill black""",
    "bee": """ellipse 45 26 9 14 fill sky
ellipse 58 26 9 14 fill sky
ellipse 50 45 24 14 fill yellow
rect 38 33 5 24 fill black
rect 49 31 5 28 fill black
rect 60 33 5 24 fill black
circle 25 43 9 fill black
circle 22 41 2 fill white
poly 73 41 73 49 83 45 fill black
curve 23 35 19 26 13 25
curve 28 34 28 25 23 20""",
    "sheep": """circle 40 36 11 fill white
circle 54 32 12 fill white
circle 67 38 11 fill white
circle 45 47 11 fill white
circle 61 48 11 fill white
circle 54 41 12 fill white white
rect 42 57 4 13 fill black
rect 62 57 4 13 fill black
ellipse 26 34 8 11 fill black
ellipse 35 29 5 3 fill black
circle 23 31 2 fill white
circle 23 31 1 fill black
circle 30 24 5 fill white""",
    "frog": """ellipse 50 48 26 17 fill green
circle 37 28 8 fill green
circle 63 28 8 fill green
circle 37 27 5 fill white
circle 63 27 5 fill white
circle 37 27 2.5 fill black
circle 63 27 2.5 fill black
curve 33 44 50 54 67 44 black 1.5
ellipse 24 60 11 7 fill green
ellipse 76 60 11 7 fill green
line 16 68 26 66 36 68 green 3
line 64 68 74 66 84 68 green 3""",
    "horse": """ellipse 52 40 21 11 fill brown
rect 34 44 5 24 fill brown
rect 42 46 5 22 fill brown
rect 58 46 5 22 fill brown
rect 66 44 5 24 fill brown
poly 32 40 44 32 31 10 21 14 fill brown
poly 30 9 22 13 7 27 12 32 27 25 fill brown
poly 26 11 28 3 32 11 fill brown
curve 31 9 40 18 44 31 black 5
circle 20 19 1.5 fill black
curve 72 36 84 42 82 60 black 5""",
    "lion": """circle 50 34 27 fill orange
circle 50 35 17 fill yellow
circle 36 20 5 fill yellow
circle 64 20 5 fill yellow
circle 43 31 2 fill black
circle 57 31 2 fill black
poly 46 38 54 38 50 43 fill brown
arc 46 43 4 190 360
arc 54 43 4 180 350
line 40 40 26 37
line 40 43 26 45
line 60 40 74 37
line 60 43 74 45""",
    "bat": """poly 44 34 26 18 6 26 10 46 20 38 28 48 36 40 44 46 fill black
poly 56 34 74 18 94 26 90 46 80 38 72 48 64 40 56 46 fill black
ellipse 50 40 8 13 fill black
circle 50 26 8 fill black
poly 43 22 43 11 50 19 fill black
poly 57 22 57 11 50 19 fill black
circle 47 25 1.8 fill yellow
circle 53 25 1.8 fill yellow
poly 47 30 49 30 48 34 fill white
poly 51 30 53 30 52 34 fill white""",
    "shark": """poly 6 38 26 26 56 25 80 36 80 42 54 51 26 50 fill gray
poly 40 26 52 8 58 26 fill gray
poly 78 39 94 22 89 39 95 56 fill gray
poly 42 46 54 46 48 62 fill gray
poly 10 40 28 48 54 50 40 44 fill white
line 14 40 18 44 21 41 25 46 28 43 32 47 black 1
circle 22 33 1.8 fill black
line 36 32 34 40
line 40 32 38 40
line 44 32 42 40""",
    "ladybug": """ellipse 50 40 25 21 fill red
circle 50 18 10 fill black
line 50 20 50 61 black 1.5
circle 38 32 4 fill black
circle 62 32 4 fill black
circle 36 47 4 fill black
circle 64 47 4 fill black
circle 44 41 3 fill black
circle 56 41 3 fill black
curve 46 10 42 5 37 5
curve 54 10 58 5 63 5
line 26 34 17 29 black 1.5
line 25 43 15 44 black 1.5
line 74 34 83 29 black 1.5
line 75 43 85 44 black 1.5
circle 46 15 1.5 fill white
circle 54 15 1.5 fill white""",
    "hedgehog": """poly 24 52 26 34 34 38 34 24 44 30 48 16 56 28 64 18 68 31 80 28 76 41 88 44 80 54 fill brown
ellipse 30 50 17 9 fill tan
circle 13 50 3 fill black
circle 25 46 1.6 fill black
ellipse 36 61 5 2.5 fill tan
ellipse 66 60 5 2.5 fill tan
line 44 44 40 38
line 54 44 52 36
line 64 44 63 36
line 72 46 74 39""",
    "crocodile": """poly 4 40 34 34 34 46 6 47 fill green
ellipse 54 42 24 9 fill green
poly 74 36 97 50 72 49 fill green
circle 33 31 5 fill green
circle 33 30 2 fill white
circle 33 30 1 fill black
poly 42 35 46 27 50 34 fill green
poly 50 34 54 26 58 34 fill green
poly 58 34 62 27 66 36 fill green
line 6 43 10 46 14 42 18 46 22 42 26 46 30 42 white 1.5
rect 42 48 6 11 fill green
rect 62 48 6 11 fill green""",
    "camel": """ellipse 54 42 21 9 fill tan
ellipse 46 31 7 9 fill tan
ellipse 62 31 7 9 fill tan
rect 36 46 4 23 fill tan
rect 44 48 4 21 fill tan
rect 60 48 4 21 fill tan
rect 68 46 4 23 fill tan
curve 36 42 26 44 23 32 23 20 tan 7
ellipse 18 17 9 5 fill tan
circle 18 15 1.2 fill black
curve 75 40 82 46 80 54 brown 2""",
    "dolphin": """curve 14 44 30 26 54 24 76 40 86 54 blue 14
poly 46 20 54 6 62 23 fill blue
poly 80 48 97 50 84 66 fill blue
poly 14 40 3 48 16 52 fill blue
poly 40 34 52 34 40 50 fill blue
circle 23 38 1.6 fill white
curve 6 66 20 60 34 66 48 60 62 66 76 60 90 66 sky 2""",
    "monkey": """circle 50 34 20 fill brown
circle 28 34 8 fill brown
circle 28 34 4 fill tan
circle 72 34 8 fill brown
circle 72 34 4 fill tan
circle 43 30 8 fill tan tan
circle 57 30 8 fill tan tan
ellipse 50 43 13 9 fill tan tan
circle 43 30 2 fill black
circle 57 30 2 fill black
circle 48 38 1 fill black
circle 52 38 1 fill black
arc 50 42 7 200 340 black 1.5""",
    "fox": """poly 50 62 22 28 78 28 fill orange
poly 22 32 22 6 42 26 fill orange
poly 78 32 78 6 58 26 fill orange
poly 26 24 26 13 35 23 fill black
poly 74 24 74 13 65 23 fill black
poly 50 62 29 36 46 44 fill white
poly 50 62 71 36 54 44 fill white
circle 41 34 2.2 fill black
circle 59 34 2.2 fill black
circle 50 60 3.5 fill black""",
    "swan": """ellipse 56 48 25 12 fill white
curve 34 46 24 36 34 24 26 12 black 7
curve 34 46 24 36 34 24 26 12 white 5
circle 25 13 5 fill white
poly 21 11 11 16 21 17 fill orange
circle 24 12 1.2 fill black
curve 44 44 58 36 78 42 black 1
poly 76 42 90 34 80 52 fill white
line 10 60 92 60 sky 3""",
    "jellyfish": """arc 50 32 20 0 180 purple 2
ellipse 50 28 21 17 fill purple
rect 28 32 44 14 fill white white
curve 30 32 40 36 50 32 60 36 70 32 purple 2
curve 34 36 30 46 38 54 32 66 purple 2
curve 44 36 40 46 48 56 42 68 purple 2
curve 56 36 52 46 60 56 54 68 purple 2
curve 66 36 62 46 70 54 64 66 purple 2
circle 43 24 2 fill black
circle 57 24 2 fill black""",
    "ant": """ellipse 72 40 15 10 fill black
ellipse 49 41 9 6 fill black
circle 29 37 9 fill black
line 45 45 36 60 black 1.5
line 50 46 50 62 black 1.5
line 55 45 64 60 black 1.5
line 24 30 14 18 black 1.5
line 31 28 28 15 black 1.5
circle 26 35 1.8 fill white""",
    "starfish": """poly 50 5 60 28 86 29 66 44 74 69 50 54 26 69 34 44 14 29 40 28 fill orange orange 4
circle 44 34 2 fill black
circle 56 34 2 fill black
arc 50 38 6 200 340 black 1.2
circle 50 16 1.5 fill yellow
circle 75 33 1.5 fill yellow
circle 25 33 1.5 fill yellow
circle 66 59 1.5 fill yellow
circle 34 59 1.5 fill yellow""",
    "flamingo": """ellipse 56 34 16 10 fill pink
curve 42 32 30 26 40 14 30 8 pink 5
circle 29 9 5 fill pink
poly 25 8 17 15 25 13 fill black
circle 29 8 1 fill black
line 54 44 54 70 48 70 pink 2
line 60 44 66 54 55 57 pink 2""",
    "kangaroo": """ellipse 48 44 14 17 fill brown
poly 40 34 36 18 46 18 56 34 fill brown
ellipse 37 15 9 6 fill brown
poly 40 11 40 1 45 10 fill brown
poly 45 11 48 2 49 12 fill brown
circle 34 13 1.3 fill black
curve 60 50 74 62 92 62 brown 6
ellipse 54 60 11 7 fill brown
line 52 68 34 68 brown 5
line 40 36 30 42 brown 3
circle 41 46 6 fill tan
circle 40 41 3.5 fill brown""",
    # ---- food and drink ----
    "egg": """ellipse 50 38 18 25 fill white black 1.5""",
    "bread": """poly 28 28 28 64 72 64 72 28 fill tan
ellipse 38 26 13 10 fill brown
ellipse 62 26 13 10 fill brown
rect 30 28 40 34 fill tan tan
ellipse 40 28 9 7 fill tan tan
ellipse 60 28 9 7 fill tan tan""",
    "lemon": """ellipse 50 38 24 17 fill yellow
poly 72 32 83 38 72 44 fill yellow
poly 28 32 18 38 28 44 fill yellow
ellipse 30 20 9 4 fill green
line 24 32 34 22 green 1.5
circle 42 34 0.8 fill orange
circle 54 42 0.8 fill orange
circle 60 32 0.8 fill orange""",
    "candy": """poly 34 38 14 24 14 52 fill pink
poly 66 38 86 24 86 52 fill pink
circle 50 38 17 fill red
curve 40 26 46 38 40 50 white 3
curve 52 22 58 38 52 54 white 3""",
    "cookie": """circle 50 38 25 fill tan brown 1.5
circle 40 28 3.5 fill brown
circle 58 26 3.5 fill brown
circle 50 40 3.5 fill brown
circle 35 44 3.5 fill brown
circle 64 42 3.5 fill brown
circle 48 55 3.5 fill brown""",
    "grapes": """circle 34 28 7 fill purple
circle 46 28 7 fill purple
circle 58 28 7 fill purple
circle 70 28 7 fill purple
circle 40 39 7 fill purple
circle 52 39 7 fill purple
circle 64 39 7 fill purple
circle 46 50 7 fill purple
circle 58 50 7 fill purple
circle 52 61 7 fill purple
line 52 22 54 8 brown 3
ellipse 64 12 10 5 fill green""",
    "pear": """ellipse 50 50 19 17 fill lime
ellipse 50 28 10 14 fill lime
ellipse 50 40 13 12 fill lime lime
line 50 15 53 6 brown 2.5
ellipse 60 9 7 3 fill green""",
    "hot dog": """ellipse 50 46 33 12 fill tan
ellipse 50 38 38 7 fill red
ellipse 50 50 33 8 fill tan
curve 18 38 26 34 34 40 42 34 50 40 58 34 66 40 74 34 82 38 yellow 2.5""",
    "donut": """circle 50 38 26 fill tan
circle 50 37 23 fill pink
circle 50 38 9 fill white
line 36 24 39 27 blue 1.5
line 60 22 63 19 yellow 1.5
line 33 42 30 45 green 1.5
line 66 40 70 41 blue 1.5
line 44 54 47 57 yellow 1.5
line 62 53 60 49 red 1.5
line 49 21 50 25 green 1.5""",
    "corn": """ellipse 50 34 12 27 fill yellow
line 44 12 44 56 orange 1
line 50 8 50 60 orange 1
line 56 12 56 56 orange 1
line 39 24 61 24 orange 1
line 38 32 62 32 orange 1
line 39 40 61 40 orange 1
poly 48 70 30 52 34 28 44 50 fill green
poly 52 70 70 52 66 28 56 50 fill green""",
    "strawberry": """poly 26 26 38 18 62 18 74 26 70 44 50 68 30 44 fill red red 5
poly 50 24 30 16 42 14 50 5 58 14 70 16 fill green
line 38 30 38 33 yellow 1.5
line 50 32 50 35 yellow 1.5
line 62 30 62 33 yellow 1.5
line 44 42 44 45 yellow 1.5
line 56 42 56 45 yellow 1.5
line 50 53 50 56 yellow 1.5""",
    "french fries": """rect 34 14 5 34 fill yellow
rect 41 8 5 40 fill yellow
rect 48 12 5 36 fill yellow
rect 55 7 5 40 fill yellow
rect 62 15 5 34 fill yellow
poly 28 34 72 34 66 68 34 68 fill red
arc 50 32 14 200 340 white 2""",
    "popcorn": """circle 36 24 7 fill white
circle 48 18 8 fill white
circle 60 22 7 fill white
circle 42 28 7 fill yellow
circle 54 28 7 fill white
circle 66 28 6 fill yellow
poly 28 30 72 30 66 68 34 68 fill white
poly 34 30 41 30 43 68 38 68 fill red
poly 47 30 54 30 53 68 48 68 fill red
poly 60 30 67 30 63 68 58 68 fill red""",
    "cup of tea": """rect 30 30 32 28 fill white
ellipse 46 30 16 4 fill brown
arc 63 42 9 -90 90 black 2.5
ellipse 46 61 26 4 fill white
curve 40 22 36 16 42 10 gray 1.5
curve 50 22 46 16 52 10 gray 1.5
line 36 32 36 42 gray 1
rect 33 42 7 7 fill yellow""",
    "lollipop": """rect 48.5 40 3 32 fill white
circle 50 25 20 fill red
curve 50 25 54 22 55 28 48 32 42 25 48 16 60 18 63 30 52 39 38 34 white 2.5""",
    "pancakes": """ellipse 50 60 34 6 fill sky
ellipse 50 53 25 6 fill tan brown
ellipse 50 46 25 6 fill tan brown
ellipse 50 39 25 6 fill tan brown
ellipse 50 32 25 6 fill tan brown
ellipse 50 31 16 4 fill brown brown
line 64 33 67 48 brown 3
rect 45 23 10 6 fill yellow""",
    "pumpkin": """ellipse 32 42 16 20 fill orange
ellipse 68 42 16 20 fill orange
ellipse 42 42 14 22 fill orange
ellipse 58 42 14 22 fill orange
ellipse 50 42 10 23 fill orange
curve 50 20 50 12 56 8 green 4
poly 36 36 44 36 40 29 fill black
poly 56 36 64 36 60 29 fill black
poly 34 46 42 50 46 47 54 50 58 47 66 46 58 57 42 57 fill black""",
    "spaghetti": """ellipse 50 52 36 12 fill white
curve 26 46 36 32 50 46 64 32 74 46 yellow 3
curve 24 50 38 40 50 54 62 40 76 50 yellow 3
curve 30 42 44 30 56 44 70 38 yellow 3
curve 34 52 46 44 56 56 68 50 yellow 3
circle 42 34 6 fill brown
circle 56 32 6 fill brown
ellipse 50 40 9 4 fill red""",
    "broccoli": """poly 43 40 57 40 55 68 45 68 fill lime
line 48 48 34 36 lime 4
line 52 48 66 36 lime 4
circle 32 30 10 fill green
circle 68 30 10 fill green
circle 42 20 11 fill green
circle 58 20 11 fill green
circle 50 32 11 fill green""",
    "birthday cake": """rect 24 38 52 26 fill pink
ellipse 50 64 32 4 fill sky
rect 24 38 52 26 fill pink
curve 24 40 30 46 36 40 42 46 48 40 54 46 60 40 66 46 72 40 76 42 white 4
rect 34 24 3 14 fill blue
rect 48 24 3 14 fill yellow
rect 62 24 3 14 fill green
ellipse 35.5 20 2 4 fill orange
ellipse 49.5 20 2 4 fill orange
ellipse 63.5 20 2 4 fill orange""",
    "taco": """circle 40 30 7 fill green
circle 52 26 7 fill green
circle 63 30 7 fill green
circle 46 28 4 fill red
circle 58 28 4 fill red
arc 50 56 28 0 180 brown 2
poly 22 56 25 42 35 32 50 28 65 32 75 42 78 56 fill yellow""",
    # ---- nature ----
    "leaf": """poly 50 8 68 22 72 40 50 62 28 40 32 22 fill green
line 50 14 50 72 brown 1.5
line 50 28 38 22 lime 1
line 50 28 62 22 lime 1
line 50 40 34 34 lime 1
line 50 40 66 34 lime 1""",
    "grass": """rect 0 60 100 15 fill green green
poly 8 60 14 34 18 60 fill green
poly 20 60 24 28 30 60 fill green
poly 32 60 40 36 42 60 fill green
poly 44 60 48 26 54 60 fill green
poly 56 60 64 34 66 60 fill green
poly 68 60 72 28 78 60 fill green
poly 80 60 88 36 90 60 fill green""",
    "beach": """rect 0 0 100 34 fill sky sky
rect 0 30 100 16 fill blue blue
rect 0 46 100 29 fill yellow yellow
circle 84 12 8 fill orange orange
line 36 22 44 62 brown 2
poly 14 28 34 14 58 22 fill red
poly 30 25 34 14 44 24 fill white
rect 56 58 26 6 fill pink
poly 82 58 92 46 86 64 fill pink""",
    "palm tree": """curve 46 70 50 50 48 26 brown 5
curve 48 26 34 14 18 28 green 4
curve 48 26 30 22 22 42 green 4
curve 48 26 62 12 80 26 green 4
curve 48 26 66 22 76 42 green 4
curve 48 26 46 12 56 5 green 4
circle 45 30 3.5 fill brown
circle 52 30 3.5 fill brown
ellipse 48 71 30 4 fill yellow""",
    "waterfall": """poly 0 14 38 14 34 60 0 60 fill gray
poly 100 14 62 14 66 60 100 60 fill gray
poly 38 14 62 14 66 60 34 60 fill sky
line 43 16 41 58 white 1.5
line 50 16 50 58 white 1.5
line 57 16 59 58 white 1.5
rect 0 60 100 15 fill blue
circle 36 60 5 fill white
circle 46 61 5 fill white
circle 56 61 5 fill white
circle 65 60 5 fill white
rect 0 9 38 6 fill green
rect 62 9 38 6 fill green""",
    "forest": """rect 0 60 100 15 fill lime lime
rect 13 52 5 12 fill brown
poly 4 54 15 22 27 54 fill green
rect 34 52 5 14 fill brown
poly 24 56 36 14 49 56 fill green
rect 57 52 5 12 fill brown
poly 47 54 59 22 71 54 fill green
rect 81 52 5 14 fill brown
poly 70 56 83 14 97 56 fill green""",
    "rose": """line 50 36 50 72 green 2.5
ellipse 40 54 9 4 fill green
ellipse 61 60 9 4 fill green
circle 50 22 15 fill red
curve 50 22 53 19 54 25 47 28 43 21 49 13 59 16 61 27 51 34 40 30 brown 1.5
line 50 46 54 43 green 1.5""",
    "sunflower": """line 50 36 50 73 green 3
ellipse 38 60 10 4 fill green
ellipse 62 56 10 4 fill green
ellipse 50 11 4 8 fill yellow
ellipse 50 43 4 8 fill yellow
ellipse 34 27 8 4 fill yellow
ellipse 66 27 8 4 fill yellow
poly 46 22 33 11 43 27 fill yellow
poly 54 22 67 11 57 27 fill yellow
poly 46 32 33 43 43 27 fill yellow
poly 54 32 67 43 57 27 fill yellow
circle 50 27 10 fill brown""",
    "snowflake": """line 50 6 50 68 sky 2.5
line 23 21 77 53 sky 2.5
line 23 53 77 21 sky 2.5
line 43 9 50 17 57 9 sky 2
line 43 65 50 57 57 65 sky 2
line 23 31 33 27 31 16 sky 2
line 77 43 67 47 69 58 sky 2
line 23 43 33 47 31 58 sky 2
line 77 31 67 27 69 16 sky 2""",
    # ---- at home ----
    "door": """rect 32 6 36 62 fill brown
rect 37 12 11 20 fill tan
rect 52 12 11 20 fill tan
rect 37 38 11 24 fill tan
rect 52 38 11 24 fill tan
circle 64 36 2 fill yellow
line 20 68 80 68 black 1.5""",
    "window": """rect 26 10 48 48 brown fill sky 4
line 50 10 50 58 brown 3
line 26 34 74 34 brown 3
rect 22 58 56 5 fill brown
line 31 28 40 17 white 1.5
line 56 28 65 17 white 1.5""",
    "spoon": """ellipse 50 18 9 13 fill gray
rect 48 30 4 40 fill gray
ellipse 48 16 3 6 fill white white""",
    "fork": """rect 41 6 3 20 fill gray
rect 48.5 6 3 20 fill gray
rect 56 6 3 20 fill gray
rect 41 24 18 7 fill gray
rect 48 31 4 39 fill gray""",
    "bottle": """rect 45 8 10 16 fill green
rect 44 4 12 5 fill brown
poly 45 22 55 22 63 34 63 70 37 70 37 34 fill green
rect 37 42 26 16 fill white""",
    "box": """poly 24 30 54 36 54 68 24 60 fill tan
poly 54 36 78 28 78 58 54 68 fill brown
poly 24 30 48 23 78 28 54 36 fill tan
poly 24 30 12 38 42 46 54 36 fill tan
poly 54 36 66 45 90 36 78 28 fill tan""",
    "sofa": """rect 20 22 60 24 fill red
rect 12 32 12 28 fill red
rect 76 32 12 28 fill red
rect 24 42 26 12 fill pink
rect 50 42 26 12 fill pink
rect 24 54 52 7 fill red
rect 16 60 4 7 fill brown
rect 80 60 4 7 fill brown""",
    "stairs": """poly 12 68 12 58 27 58 27 48 42 48 42 38 57 38 57 28 72 28 72 18 88 18 88 68 fill gray black 1.5
line 12 40 72 0 brown 3
line 18 58 18 37 brown 1.5
line 34 48 34 26 brown 1.5
line 50 38 50 15 brown 1.5""",
    "bathtub": """poly 16 36 84 36 76 60 24 60 fill white black 1.5
rect 12 33 76 4 fill white
circle 26 64 3 fill gray
circle 74 64 3 fill gray
line 80 33 80 20 70 20 70 25 gray 3
circle 30 28 6 fill sky
circle 40 26 7 fill white
circle 50 28 6 fill sky
circle 58 29 4 fill white""",
    "toothbrush": """rect 10 38 62 6 fill blue
rect 68 38 22 5 fill blue
rect 70 26 3 12 fill white
rect 74 26 3 12 fill sky
rect 78 26 3 12 fill white
rect 82 26 3 12 fill sky
rect 86 26 3 12 fill white
curve 70 24 76 18 82 24 90 20 white 4
curve 70 24 76 19 82 24 90 20 red 2""",
    "mirror": """ellipse 50 28 19 23 brown fill sky 4
rect 47 51 6 20 fill brown
line 41 28 52 14 white 2
line 46 34 58 19 white 2""",
    "television": """rect 18 18 64 42 fill black
rect 22 22 56 34 fill sky
line 50 18 36 4 black 1.5
line 50 18 64 4 black 1.5
line 34 60 28 70 black 2
line 66 60 72 70 black 2
circle 64 30 5 fill yellow
poly 24 55 40 36 54 55 fill green""",
    "fridge": """rect 32 5 36 63 fill white black 1.5
line 32 27 68 27 black 1.5
line 37 12 37 22 gray 2.5
line 37 32 37 48 gray 2.5
rect 36 68 5 3 fill black
rect 59 68 5 3 fill black
rect 54 34 8 6 fill yellow
circle 56 13 2 fill red""",
    "broom": """line 72 4 48 42 brown 3
poly 42 38 54 46 44 70 20 58 fill yellow
line 42 38 54 46 red 3
line 45 46 28 61
line 48 48 36 66""",
    "frying pan": """circle 40 38 24 fill black
circle 40 38 20 fill gray
rect 62 35 32 6 fill black
circle 38 38 11 fill white
circle 39 38 5 fill yellow""",
    "toilet": """rect 58 10 20 28 fill white black 1.5
rect 56 7 24 4 fill white
ellipse 44 38 22 6 fill white black 1.5
ellipse 44 38 15 3 fill sky
poly 24 41 66 41 56 58 36 58 fill white black 1.5
rect 36 57 22 10 fill white black 1.5
line 61 17 67 17 gray 2""",
    "light bulb": """circle 50 27 19 fill yellow
poly 41 43 59 43 57 52 43 52 fill yellow
rect 43 52 14 4 fill gray
rect 43 56 14 4 fill gray
rect 45 60 10 4 fill gray
line 45 44 45 32 50 36 55 32 55 44 orange 1.2
line 22 27 14 27 orange 1.5
line 78 27 86 27 orange 1.5
line 30 9 25 4 orange 1.5
line 70 9 75 4 orange 1.5""",
    "washing machine": """rect 24 8 52 60 fill white black 1.5
line 24 20 76 20 black 1
circle 50 44 18 fill gray
circle 50 44 14 fill sky
curve 37 46 44 41 51 47 58 42 63 46 blue 2
circle 68 14 2.5 fill gray
rect 29 12 14 4 fill gray""",
    "toaster": """rect 34 14 14 20 fill tan brown 1.5
rect 53 14 14 20 fill tan brown 1.5
rect 22 30 56 32 fill gray black 1.5
rect 78 40 6 4 fill black
rect 27 62 6 4 fill black
rect 67 62 6 4 fill black
line 30 38 30 54 white 2""",
    "alarm clock": """circle 34 14 8 fill red
circle 66 14 8 fill red
line 36 58 28 70 black 3
line 64 58 72 70 black 3
circle 50 38 24 fill red
circle 50 38 19 fill white
line 50 38 50 24 black 2
line 50 38 60 42 black 2
line 50 21 50 23
line 50 53 50 55
line 33 38 35 38
line 65 38 67 38""",
    # ---- clothes ----
    "shoe": """poly 22 26 42 26 48 40 72 46 82 54 82 60 22 60 fill blue
rect 20 59 64 6 fill white
line 44 34 52 30 white 2
line 48 39 56 35 white 2
line 54 42 62 38 white 2""",
    "sock": """poly 40 6 60 6 60 44 74 56 70 66 56 67 40 54 fill red
rect 38 5 24 8 fill white
line 40 22 60 22 white 3
line 40 32 60 32 white 3""",
    "dress": """poly 40 10 60 10 58 30 78 66 22 66 42 30 fill pink
line 42 10 40 3 pink 2
line 58 10 60 3 pink 2
rect 41 28 18 4 fill purple
line 40 40 34 64 purple 1
line 50 36 50 64 purple 1
line 60 40 66 64 purple 1""",
    "pants": """poly 32 8 68 8 74 68 56 68 50 28 44 68 26 68 fill blue
rect 32 8 36 5 fill brown
line 50 13 50 28
rect 48 8 4 5 fill yellow
line 34 18 40 14
line 66 18 60 14""",
    "ring": """circle 50 46 20 yellow 5
poly 38 16 44 8 56 8 62 16 50 28 fill sky
line 38 16 62 16 blue 1
line 44 8 50 28 blue 1
line 56 8 50 28 blue 1""",
    "scarf": """ellipse 50 22 22 9 fill red
ellipse 50 20 12 4 fill white
poly 54 26 68 24 72 60 58 62 fill red
line 56 36 69 34 yellow 3
line 58 48 71 46 yellow 3
line 59 62 59 69 red 1.5
line 64 61 64 68 red 1.5
line 70 60 71 67 red 1.5""",
    "tie": """poly 44 6 56 6 54 16 46 16 fill red
poly 46 16 54 16 60 54 50 68 40 54 fill red
line 44 28 55 20 white 2
line 42 42 57 32 white 2
line 42 54 59 44 white 2""",
    "backpack": """arc 50 12 8 0 180 black 2.5
poly 30 20 36 10 64 10 70 20 70 66 30 66 fill blue
rect 36 40 28 20 fill sky
line 36 46 64 46 black 1
line 30 26 70 26 black 1
rect 24 40 6 20 fill sky
rect 70 40 6 20 fill sky""",
    "sunglasses": """ellipse 32 36 15 12 fill black
ellipse 68 36 15 12 fill black
curve 46 33 50 30 54 33 black 3
line 17 33 6 26 black 3
line 83 33 94 26 black 3
line 25 38 32 28 white 1.5
line 61 38 68 28 white 1.5""",
    "bow tie": """poly 50 37 20 18 20 56 fill red
poly 50 37 80 18 80 56 fill red
rect 44 30 12 14 fill red
circle 30 32 2 fill white
circle 28 43 2 fill white
circle 70 32 2 fill white
circle 72 43 2 fill white""",
    "top hat": """rect 34 10 32 44 fill black
ellipse 50 54 32 5 fill black
rect 34 42 32 7 fill red""",
    # ---- places ----
    "school": """rect 14 34 72 32 fill orange
rect 38 24 24 42 fill orange
poly 34 24 50 10 66 24 fill red
circle 50 31 4 fill white
line 50 31 50 28
line 50 31 52 31
rect 45 52 10 14 fill brown
rect 19 40 7 8 fill sky
rect 29 40 7 8 fill sky
rect 64 40 7 8 fill sky
rect 75 40 7 8 fill sky
line 50 10 50 0 gray 1.5
poly 50 0 62 3 50 6 fill red""",
    "bridge": """rect 0 58 100 17 fill blue blue
rect 0 42 100 6 fill red
rect 24 10 5 54 fill red
rect 71 10 5 54 fill red
curve 26 12 38 32 50 38 62 32 74 12 red 2
line 26 12 0 40 red 2
line 74 12 100 40 red 2
line 36 28 36 42 red 1
line 44 35 44 42 red 1
line 56 35 56 42 red 1
line 64 28 64 42 red 1""",
    "church": """rect 40 30 46 36 fill white
poly 36 30 63 14 90 30 fill brown
rect 16 26 22 40 fill white
poly 13 26 27 8 41 26 fill brown
line 27 8 27 0 black 1.5
line 23 3 31 3 black 1.5
rect 22 50 10 16 fill brown
circle 27 36 4 fill sky
rect 50 38 6 14 fill sky
rect 61 38 6 14 fill sky
rect 72 38 6 14 fill sky""",
    "road": """rect 0 0 100 28 fill sky sky
rect 0 28 100 47 fill green green
poly 45 28 55 28 90 75 10 75 fill gray
rect 49.4 31 1.2 5 fill white white
rect 49 40 2 8 fill white white
rect 48.5 53 3 12 fill white white""",
    "farm": """rect 0 58 100 17 fill green green
rect 14 32 32 28 fill red
poly 10 32 18 18 30 12 42 18 50 32 fill red
rect 24 44 12 16 fill white
line 24 44 36 60 red 1.5
line 36 44 24 60 red 1.5
rect 54 20 12 40 fill gray
arc 60 20 6 0 180 gray 2
ellipse 60 19 6 6 fill gray
ellipse 80 54 9 6 fill white
circle 71 51 4 fill black
rect 74 59 2 6 fill black
rect 84 59 2 6 fill black""",
    "hospital": """rect 22 14 56 54 fill white black 1.5
rect 46 18 8 20 fill red red
rect 40 24 20 8 fill red red
rect 44 52 12 16 fill sky
rect 28 20 7 7 fill sky
rect 65 20 7 7 fill sky
rect 28 36 7 7 fill sky
rect 65 36 7 7 fill sky
rect 28 52 7 7 fill sky
rect 65 52 7 7 fill sky""",
    "skyscraper": """rect 10 42 18 28 fill gray
rect 74 36 18 34 fill gray
rect 36 10 28 60 fill blue
line 50 10 50 0 black 1.5
rect 40 15 5 5 fill yellow
rect 48 15 5 5 fill yellow
rect 56 15 5 5 fill yellow
rect 40 26 5 5 fill yellow
rect 48 26 5 5 fill yellow
rect 56 26 5 5 fill yellow
rect 40 37 5 5 fill yellow
rect 48 37 5 5 fill yellow
rect 56 37 5 5 fill yellow
rect 40 48 5 5 fill yellow
rect 48 48 5 5 fill yellow
rect 56 48 5 5 fill yellow
rect 46 59 8 11 fill black""",
    # ---- getting around ----
    "airplane": """ellipse 50 38 38 8 fill white black 1.5
poly 44 40 62 40 44 64 36 64 fill gray
poly 48 32 58 32 46 16 40 16 fill gray
poly 14 34 6 16 16 16 26 32 fill red
circle 40 36 2 fill sky
circle 48 36 2 fill sky
circle 56 36 2 fill sky
circle 64 36 2 fill sky
poly 76 32 85 35 76 37 fill sky""",
    "truck": """rect 6 18 56 36 fill red
poly 64 28 80 28 92 42 92 54 64 54 fill blue
poly 70 32 79 32 86 42 70 42 fill sky
circle 22 56 8 fill black
circle 22 56 3 fill gray
circle 44 56 8 fill black
circle 44 56 3 fill gray
circle 78 56 8 fill black
circle 78 56 3 fill gray""",
    "wheel": """circle 50 38 28 fill black
circle 50 38 20 fill white
circle 50 38 5 fill gray
line 50 18 50 58 gray 2
line 30 38 70 38 gray 2
line 36 24 64 52 gray 2
line 64 24 36 52 gray 2""",
    "helicopter": """ellipse 40 42 22 15 fill red
rect 58 36 32 5 fill red
poly 86 38 94 24 94 46 fill red
poly 24 32 38 28 38 44 19 44 fill sky
line 42 27 42 16 black 2
line 8 16 78 16 black 2.5
line 32 56 30 64 black 1.5
line 50 56 52 64 black 1.5
line 20 65 64 65 black 2.5
circle 92 32 5 black 1.5""",
    "submarine": """rect 0 0 100 75 fill sky sky
ellipse 50 44 34 15 fill yellow
rect 42 20 18 14 fill yellow
line 50 20 50 9 60 9 black 2.5
circle 34 43 5 fill white
circle 50 43 5 fill white
circle 66 43 5 fill white
poly 82 44 94 34 94 54 fill gray
circle 14 26 2 white 1
circle 10 16 3 white 1""",
    "tractor": """rect 44 30 38 18 fill green
rect 22 12 24 36 fill green
rect 26 16 16 14 fill sky
rect 68 16 4 14 fill black
circle 30 52 16 fill black
circle 30 52 8 fill yellow
circle 74 58 9 fill black
circle 74 58 4 fill yellow
circle 71 9 3 fill gray""",
    "ambulance": """rect 10 18 52 38 fill white black 1.5
poly 62 26 78 26 90 42 90 56 62 56 fill white black 1.5
poly 66 30 77 30 85 42 66 42 fill sky
rect 32 25 6 20 fill red red
rect 25 32 20 6 fill red red
rect 52 12 9 6 fill blue
circle 26 58 8 fill black
circle 26 58 3 fill gray
circle 76 58 8 fill black
circle 76 58 3 fill gray""",
    "anchor": """circle 50 11 6 gray 3
line 50 17 50 66 gray 5
line 36 25 64 25 gray 4
arc 50 40 25 190 350 gray 5
poly 20 46 32 44 24 34 fill gray
poly 80 46 68 44 76 34 fill gray""",
    "fire truck": """rect 8 26 58 28 fill red
poly 66 22 84 22 92 38 92 54 66 54 fill red
poly 71 26 82 26 88 38 71 38 fill sky
line 6 16 66 16 gray 2
line 6 22 66 22 gray 2
line 14 16 14 22 gray 2
line 26 16 26 22 gray 2
line 38 16 38 22 gray 2
line 50 16 50 22 gray 2
rect 74 16 7 6 fill blue
circle 24 56 8 fill black
circle 24 56 3 fill gray
circle 78 56 8 fill black
circle 78 56 3 fill gray""",
    "stop sign": """rect 48 44 4 30 fill gray
poly 40 4 60 4 74 18 74 34 60 48 40 48 26 34 26 18 fill red white 2
rect 34 22 32 8 fill white white""",
    # ---- people ----
    "hand": """rect 36 34 26 28 fill tan
rect 36 12 6 26 fill tan
rect 43 7 6 30 fill tan
rect 50 9 6 28 fill tan
rect 57 15 5 22 fill tan
poly 36 54 36 42 22 30 17 34 fill tan
rect 37 33 24 8 fill tan tan
rect 40 62 18 12 fill tan""",
    "nose": """curve 54 8 50 26 34 44 40 52 50 50 black 2.5
curve 50 50 56 56 64 50 66 42 black 2.5
ellipse 46 51 3 2 fill black
ellipse 58 51 3 2 fill black""",
    "foot": """poly 36 6 56 6 58 40 82 54 82 64 34 64 fill tan
circle 82 57 6 fill tan
circle 78 50 3.6 fill tan
circle 72 46 3.2 fill tan
circle 67 43 3 fill tan
circle 62 41 2.8 fill tan""",
    "ear": """ellipse 52 30 17 22 fill tan
ellipse 46 52 9 12 fill tan
ellipse 48 40 11 16 fill tan tan
curve 42 24 52 16 62 26 58 40 50 44 brown 2
curve 46 32 52 28 54 36 48 42 brown 2""",
    "mouth": """poly 20 36 40 22 50 27 60 22 80 36 60 54 40 54 fill red
poly 26 36 50 33 74 36 58 46 42 46 fill black
rect 38 34 24 5 fill white
ellipse 50 46 9 4 fill pink""",
    "king": _person("red", "blue", "poly 39 13 38 0 45 7 50 0 55 7 62 0 61 13 fill yellow",
                    "poly 42 24 58 24 50 36 fill brown\nline 71 48 71 22 yellow 2.5\ncircle 71 20 4 fill yellow"),
    "queen": """poly 41 30 59 30 74 70 26 70 fill purple
circle 50 20 9 fill tan
curve 41 16 38 26 41 32 brown 4
curve 59 16 62 26 59 32 brown 4
poly 41 12 40 1 46 7 50 0 54 7 60 1 59 12 fill yellow
line 42 34 30 46 tan 3
line 58 34 70 46 tan 3
circle 47 19 1.2 fill black
circle 53 19 1.2 fill black
arc 50 21 4 200 340 red 1.5
circle 50 32 1.5 fill yellow""",
    "pirate": _person("white", "black", "poly 34 14 40 4 50 1 60 4 66 14 fill black\ncircle 50 8 3 fill white",
                      "line 41 15 59 21 black 1.2\ncircle 53 19 3 fill black\nline 42 34 58 34 red 2.5\nline 42 40 58 40 red 2.5\nline 42 46 58 46 red 2.5\nline 69 45 86 22 gray 3\nline 66 42 73 48 yellow 2.5"),
    "chef": _person("white", "gray", "circle 43 7 6 fill white\ncircle 50 4 6 fill white\ncircle 57 7 6 fill white\nrect 41 8 18 6 fill white",
                    "circle 47 34 1 fill black\ncircle 53 34 1 fill black\ncircle 47 41 1 fill black\ncircle 53 41 1 fill black\nline 69 45 80 38 brown 2\nellipse 85 35 8 4 fill black"),
    "cowboy": _person("red", "blue", "ellipse 50 12 20 3.5 fill brown\npoly 41 12 43 2 50 5 57 2 59 12 fill brown",
                      "poly 43 30 57 30 50 38 fill yellow\nrect 41 48 18 3 fill brown\ncurve 69 45 82 36 90 48 78 54 72 46 brown 1.5"),
    "astronaut": """circle 50 20 15 fill white black 1.5
circle 50 20 10 fill blue
rect 38 34 24 20 fill white black 1.5
line 40 38 26 48 gray 7
line 60 38 74 48 gray 7
rect 40 54 9 14 fill white black 1.5
rect 51 54 9 14 fill white black 1.5
rect 44 40 12 7 fill gray
circle 47 43 1.2 fill red
circle 53 43 1.2 fill green
line 45 18 49 13 white 1.5
circle 12 12 1 fill yellow
circle 88 16 1 fill yellow
circle 84 60 1 fill yellow""",
    # ---- fun and sport ----
    "swing": """line 22 70 32 8 brown 3
line 78 70 68 8 brown 3
line 30 8 70 8 brown 3
line 43 8 43 52 gray 1.5
line 57 8 57 52 gray 1.5
rect 40 51 20 4 fill red""",
    "soccer": """circle 50 38 27 fill white black 1.5
poly 50 28 60 35 56 47 44 47 40 35 fill black
line 50 28 50 12 black 1.5
line 60 35 75 30 black 1.5
line 56 47 65 59 black 1.5
line 44 47 35 59 black 1.5
line 40 35 25 30 black 1.5
poly 43 12 57 12 50 18 fill black
poly 76 26 76 40 70 34 fill black
poly 24 26 24 40 30 34 fill black
poly 60 62 70 54 64 53 fill black
poly 40 62 30 54 36 53 fill black""",
    "basketball": """circle 50 38 27 fill orange black 1.5
line 50 11 50 65 black 1.5
line 23 38 77 38 black 1.5
curve 32 18 42 38 32 58 black 1.5
curve 68 18 58 38 68 58 black 1.5""",
    "piano": """rect 14 10 72 24 fill black
rect 14 34 72 16 fill white
line 23 34 23 50
line 32 34 32 50
line 41 34 41 50
line 50 34 50 50
line 59 34 59 50
line 68 34 68 50
line 77 34 77 50
rect 21 34 4 9 fill black
rect 30 34 4 9 fill black
rect 48 34 4 9 fill black
rect 57 34 4 9 fill black
rect 66 34 4 9 fill black
rect 16 50 5 20 fill black
rect 79 50 5 20 fill black""",
    "trumpet": """line 10 34 70 34 yellow 4
poly 66 32 88 16 88 52 66 36 fill yellow
curve 26 34 24 52 40 54 56 52 56 34 yellow 4
rect 5 31 5 6 fill gray
rect 32 20 4 28 fill yellow
rect 40 20 4 28 fill yellow
rect 48 20 4 28 fill yellow
circle 34 19 2 fill gray
circle 42 19 2 fill gray
circle 50 19 2 fill gray""",
    "teddy bear": """circle 38 10 6 fill brown
circle 62 10 6 fill brown
ellipse 50 50 17 18 fill brown
ellipse 50 51 10 12 fill tan
circle 50 21 15 fill brown
ellipse 50 26 7 5 fill tan
circle 44 18 1.6 fill black
circle 56 18 1.6 fill black
circle 50 24 2 fill black
ellipse 31 43 6 9 fill brown
ellipse 69 43 6 9 fill brown
ellipse 36 66 9 7 fill brown
ellipse 64 66 9 7 fill brown
poly 50 36 42 32 42 40 fill red
poly 50 36 58 32 58 40 fill red""",
    "trophy": """arc 32 22 9 90 270 yellow 3
arc 68 22 9 -90 90 yellow 3
poly 32 8 68 8 64 32 54 42 46 42 36 32 fill yellow
rect 47 42 6 12 fill yellow
rect 36 54 28 6 fill brown
rect 32 60 36 8 fill brown
poly 50 14 53 21 60 21 54 26 56 33 50 28 44 33 46 26 40 21 47 21 fill white""",
    "dartboard": """circle 50 38 29 fill black
circle 50 38 24 fill white
circle 50 38 18 fill red
circle 50 38 12 fill white
circle 50 38 6 fill red
line 52 36 76 14 gray 2.5
poly 74 16 76 7 88 5 86 14 fill blue""",
    "seesaw": """poly 50 44 40 68 60 68 fill blue
line 12 56 88 32 red 4
line 20 54 18 44 black 2
line 80 34 78 24 black 2
circle 20 38 5 fill tan
rect 16 43 8 10 fill green
circle 80 15 5 fill tan
rect 76 20 8 11 fill purple""",
    "sandcastle": """rect 0 60 100 15 fill yellow yellow
rect 26 36 48 28 fill tan brown
rect 18 26 14 38 fill tan brown
rect 68 26 14 38 fill tan brown
rect 18 21 4 6 fill tan brown
rect 28 21 4 6 fill tan brown
rect 68 21 4 6 fill tan brown
rect 78 21 4 6 fill tan brown
poly 44 64 44 52 50 46 56 52 56 64 fill brown
line 50 36 50 16 brown 1.5
poly 50 16 62 20 50 24 fill red
poly 84 66 96 66 94 56 86 56 fill blue""",
    # ---- things ----
    "bell": """poly 38 20 44 11 56 11 62 20 66 48 74 56 26 56 34 48 fill yellow
circle 50 8 4 yellow 2
circle 50 60 5 fill brown
line 36 47 64 47 orange 2""",
    "phone": """rect 34 5 32 64 fill black
rect 37 12 26 46 fill sky
circle 50 63.5 2.6 fill white
line 46 8.5 54 8.5 gray 1.2
rect 40 16 6 6 fill red
rect 49 16 6 6 fill green
rect 40 26 6 6 fill yellow
rect 49 26 6 6 fill purple""",
    "camera": """rect 16 24 68 40 fill black
rect 38 16 24 10 fill black
circle 50 44 16 fill gray
circle 50 44 11 fill blue
circle 46 40 3 fill white
rect 70 29 9 6 fill yellow
rect 21 20 9 4 fill red""",
    "saw": """poly 8 30 66 24 66 50 8 42 fill gray
line 8 42 12 47 16 43 20 48 24 44 28 49 32 45 36 50 40 46 44 51 48 47 52 52 56 48 60 53 66 50 black 1.2
poly 66 20 90 22 92 54 66 56 fill brown
ellipse 79 38 6 10 fill white""",
    "bucket": """arc 50 26 24 0 180 gray 2
poly 24 26 76 26 68 66 32 66 fill blue
ellipse 50 26 26 5 fill sky""",
    "computer": """rect 22 6 56 38 fill black
rect 26 10 48 30 fill sky
rect 46 44 8 8 fill gray
rect 36 52 28 3 fill gray
rect 22 59 48 9 fill gray
line 26 62 66 62 white 1.2
line 26 65 66 65 white 1.2
ellipse 80 64 4 5 fill gray""",
    "battery": """rect 18 24 58 28 fill green
rect 18 24 18 28 fill black
rect 76 32 6 12 fill gray
line 62 32 62 44 white 2.5
line 56 38 68 38 white 2.5
line 23 38 31 38 white 2.5""",
    "microphone": """circle 62 18 13 fill gray
line 52 12 70 27 black 1
line 56 8 73 22 black 1
line 52 24 68 8 black 1
line 57 29 74 14 black 1
poly 50 24 57 31 24 68 17 62 fill black
rect 32 46 5 4 fill red""",
    "headphones": """arc 50 38 26 0 180 black 5
rect 18 36 13 24 fill red
rect 69 36 13 24 fill red
rect 29 38 5 20 fill black
rect 66 38 5 20 fill black""",
    "shovel": """rect 47 12 6 32 fill brown
rect 39 6 22 6 fill brown
poly 36 42 64 42 64 58 50 72 36 58 fill gray""",
    "screwdriver": """rect 40 4 20 28 fill red
rect 44 32 12 4 fill red
rect 48 36 4 28 fill gray
poly 46 62 54 62 52 71 48 71 fill gray
line 46 8 46 28 orange 1.5
line 54 8 54 28 orange 1.5""",
    "treasure chest": """ellipse 50 30 32 16 fill brown
rect 18 34 64 32 fill brown
rect 18 32 64 5 fill yellow
rect 26 34 5 32 fill yellow
rect 69 34 5 32 fill yellow
circle 40 31 4 fill yellow
circle 48 29 4 fill yellow
circle 56 31 4 fill yellow
rect 45 38 10 11 fill yellow
circle 50 43 1.8 fill black""",
    "magnifying glass": """line 56 46 80 70 brown 6
circle 42 30 22 fill sky black 4
line 30 28 40 17 white 2.5""",
    "envelope": """rect 16 16 68 44 fill white black 1.5
line 16 16 50 42 84 16 black 1.5
line 16 60 42 36 black 1
line 84 60 58 36 black 1
circle 50 40 5 fill red""",
    "suitcase": """rect 40 10 20 10 black 3
rect 16 20 68 44 fill brown
rect 26 20 5 44 fill tan
rect 69 20 5 44 fill tan
rect 46 24 8 5 fill yellow""",
    "globe": """circle 50 30 23 fill blue
poly 36 18 48 14 50 24 42 30 34 28 fill green
poly 44 34 52 36 48 48 43 42 fill green
poly 58 20 68 22 70 34 60 38 56 28 fill green
arc 50 30 28 240 60 brown 2.5
rect 48 57 4 8 fill brown
ellipse 50 67 16 3 fill brown""",
    "telescope": """poly 18 42 24 52 56 36 50 24 fill blue
poly 50 22 57 37 82 25 76 11 fill gray
line 46 42 30 70 brown 2.5
line 46 42 48 70 brown 2.5
line 46 42 64 70 brown 2.5
poly 12 47 15 53 22 49 19 43 fill black
circle 90 8 1.5 fill yellow
circle 94 18 1 fill yellow""",
    "flashlight": """rect 10 32 40 14 fill black
poly 50 32 62 24 62 54 50 46 fill gray
poly 62 24 96 8 96 70 62 54 fill yellow
rect 26 29 8 3 fill red""",
    # ---- make-believe ----
    "witch": """poly 41 32 59 32 72 70 28 70 fill black
circle 50 23 9 fill lime
ellipse 50 15 19 3 fill black
poly 41 15 52 0 60 15 fill black
rect 42 11 17 3 fill purple
circle 47 22 1.2 fill black
circle 53 22 1.2 fill black
poly 49 24 56 27 49 28 fill lime
line 42 20 38 36 orange 2.5
line 58 20 62 36 orange 2.5
line 57 38 72 46 black 4
line 76 18 72 66 brown 2.5
poly 69 58 76 58 80 72 64 72 fill yellow""",
    "dragon": """ellipse 50 48 20 13 fill green
poly 48 40 30 12 66 18 70 38 fill lime
curve 34 44 24 36 26 24 green 8
ellipse 20 20 11 6 fill green
poly 24 15 26 7 30 16 fill yellow
circle 20 17 1.6 fill black
poly 9 20 0 14 3 21 0 28 fill orange orange
poly 9 20 1 19 1 24 fill red red
curve 68 50 82 60 94 48 green 5
poly 90 48 98 40 97 53 fill lime
rect 38 58 6 11 fill green
rect 56 58 6 11 fill green
ellipse 48 53 12 7 fill yellow""",
    "monster": """ellipse 50 42 25 26 fill purple
poly 32 24 28 6 42 18 fill yellow
poly 68 24 72 6 58 18 fill yellow
circle 50 32 10 fill white
circle 50 33 4.5 fill black
poly 34 48 66 48 60 60 40 60 fill black
poly 38 48 44 48 41 54 fill white
poly 47 48 53 48 50 54 fill white
poly 56 48 62 48 59 54 fill white
curve 27 44 16 40 12 28 purple 5
curve 73 44 84 40 88 28 purple 5
ellipse 40 68 8 4 fill purple
ellipse 60 68 8 4 fill purple""",
    "angel": """ellipse 30 36 15 10 fill sky
ellipse 70 36 15 10 fill sky
poly 43 30 57 30 70 68 30 68 fill white black 1
circle 50 21 9 fill tan
ellipse 50 6 10 2.6 yellow 2.5
arc 50 19 9 0 180 yellow 4
circle 47 21 1.2 fill black
circle 53 21 1.2 fill black
arc 50 22 4 200 340
line 44 38 50 46 56 38 tan 2.5""",
    "mermaid": """ellipse 50 20 14 15 fill red
circle 50 18 9 fill tan
rect 45 26 10 14 fill tan
circle 46.5 33 3 fill purple
circle 53.5 33 3 fill purple
poly 42 39 58 39 58 52 50 62 44 52 fill green
poly 50 60 34 72 50 68 66 72 fill green
line 45 29 33 40 tan 3
line 55 29 67 40 tan 3
circle 47 17 1.2 fill black
circle 53 17 1.2 fill black
arc 50 19 4 200 340 red 1.2
curve 4 60 14 56 24 60 sky 2
curve 74 60 84 56 94 60 sky 2""",
    "unicorn": """ellipse 54 42 21 11 fill white black 1.2
rect 36 48 5 20 fill white
rect 44 50 5 18 fill white
rect 60 50 5 18 fill white
rect 68 48 5 20 fill white
poly 34 44 46 34 34 14 24 18 fill white
poly 33 13 24 17 10 30 15 35 29 28 fill white
poly 25 15 14 0 30 12 fill yellow
curve 34 12 42 20 46 34 pink 5
curve 37 12 46 20 50 32 purple 3
circle 23 23 1.5 fill black
curve 74 38 86 44 82 60 pink 5""",
    "wizard": """poly 40 32 60 32 72 70 28 70 fill blue
circle 50 24 9 fill tan
poly 41 27 59 27 50 50 fill white
poly 37 17 54 -4 63 17 fill blue
circle 48 11 1.8 fill yellow
circle 54 6 1.4 fill yellow
circle 40 58 1.8 fill yellow
circle 58 62 1.8 fill yellow
circle 47 22 1.2 fill black
circle 53 22 1.2 fill black
line 59 38 74 46 blue 4
line 76 20 76 70 brown 2.5
circle 76 17 4 fill sky""",
    "santa claus": _person("red", "red", "poly 41 14 58 14 68 4 52 2 fill red\ncircle 69 5 3 fill white\nrect 40 12 20 4 fill white",
                           "poly 41 23 59 23 55 36 45 36 fill white\narc 50 24 3 200 340 red 1.2\nrect 41 45 18 4 fill black\nrect 48 45 4 4 fill yellow\ncircle 76 46 11 fill brown\nrect 42 64 7 6 fill black\nrect 51 64 7 6 fill black"),
    "treasure map": """rect 12 10 76 56 fill tan brown 2
curve 22 24 34 20 38 34 50 36 56 50 brown 1.5
line 66 44 78 56 red 3
line 78 44 66 56 red 3
poly 26 56 34 42 42 56 fill gray
circle 70 22 6 fill green
line 70 22 70 32 brown 2
curve 16 40 22 37 28 40 blue 1.5""",
    # ---- doing something ----
    "sleeping": """rect 8 44 84 14 fill brown
rect 8 30 5 38 fill brown
rect 88 40 5 28 fill brown
ellipse 26 40 13 6 fill white
circle 28 35 8 fill tan
rect 36 34 52 16 fill blue
line 23 34 27 34 black 1.2
line 30 34 34 34 black 1.2
circle 72 14 8 fill yellow yellow
circle 76 12 7 fill white white
circle 52 12 1 fill yellow
circle 88 22 1 fill yellow""",
    "crying": """circle 50 38 27 fill yellow
line 36 31 45 27 black 1.8
line 64 31 55 27 black 1.8
circle 41 34 2.5 fill black
circle 59 34 2.5 fill black
arc 50 58 9 20 160 black 2
poly 39 38 43 38 45 48 41 52 37 48 fill sky
poly 57 38 61 38 63 48 59 52 55 48 fill sky
ellipse 40 60 3 5 fill sky
ellipse 61 61 3 5 fill sky""",
    "camping": """rect 0 58 100 17 fill green green
poly 10 60 34 18 58 60 fill orange
poly 26 60 34 34 42 60 fill black
line 68 62 84 58 brown 3
line 68 58 84 62 brown 3
poly 70 58 76 36 82 58 fill orange
poly 73 58 76 46 79 58 fill yellow
circle 86 12 6 fill yellow
circle 66 10 1 fill yellow
circle 74 20 1 fill yellow""",
}
