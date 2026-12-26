"""Little drawings the computer players know by heart, in the same words the sisters draw with (see drawing.py `parse`).

One command per line on a sheet 100 wide and 75 high, y downward. In the order somebody would draw them.
"""

RECIPES = {
    # ---- animals ----
    "cat": """ellipse 50 52 18 15 fill orange
circle 50 29 13 fill orange
poly 39 23 38 9 48 17 fill orange
poly 61 23 62 9 52 17 fill orange
circle 45 28 1.6 fill black
circle 55 28 1.6 fill black
poly 48.5 32 51.5 32 50 34 fill pink
arc 47.5 34 2.5 190 350
arc 52.5 34 2.5 190 350
line 41 32 28 30
line 41 34 28 36
line 59 32 72 30
line 59 34 72 36
curve 67 58 80 58 84 46 78 38 orange 4
ellipse 43 66 5 3 fill orange
ellipse 57 66 5 3 fill orange""",
    "dog": """ellipse 45 46 21 11 fill brown
rect 27 52 5 16 fill brown
rect 36 54 5 14 fill brown
rect 51 54 5 14 fill brown
rect 60 52 5 16 fill brown
circle 71 32 11 fill brown
ellipse 81 36 8 5 fill tan
circle 88 34 2.2 fill black
circle 73 29 1.6 fill black
ellipse 63 34 4 10 fill black
curve 25 42 17 36 14 26 brown 3
curve 78 40 82 42 86 40""",
    "fish": """ellipse 46 38 24 14 fill orange
poly 67 38 86 24 86 52 fill orange
poly 40 25 54 25 48 14 fill yellow
circle 32 35 3 fill white
circle 32 35 1.2 fill black
arc 22 42 5 270 360
arc 40 38 10 300 60
line 74 34 83 30
line 74 42 83 46
circle 14 26 2 blue
circle 10 18 3 blue""",
    "bird": """ellipse 46 42 18 13 fill blue
circle 64 30 9 fill blue
poly 72 28 84 32 72 34 fill orange
circle 66 28 1.6 fill black
poly 30 40 12 32 14 46 fill blue
ellipse 43 41 10 6 fill sky
line 44 55 42 66
line 50 55 50 66
line 38 66 46 66
line 46 66 54 66""",
    "snake": """curve 12 58 24 48 36 58 48 66 60 56 58 44 48 38 52 26 66 24 76 26 green 7
ellipse 80 26 9 6 fill green green
circle 82 23 1.5 fill black
line 88 27 95 27 red 1
line 95 27 98 25 red 1
line 95 27 98 29 red 1""",
    "duck": """ellipse 44 48 23 13 fill yellow
circle 66 28 10 fill yellow
poly 75 26 88 29 75 33 fill orange
circle 68 25 1.6 fill black
poly 22 46 10 36 26 40 fill yellow
curve 34 44 44 56 56 44
line 8 60 30 62 52 60 74 62 94 60 blue 1.5""",
    "rabbit": """ellipse 50 55 16 14 fill white
ellipse 44 14 4 13 fill white
ellipse 56 14 4 13 fill white
ellipse 44 15 2 9 fill pink pink
ellipse 56 15 2 9 fill pink pink
circle 50 34 12 fill white
circle 45 32 1.6 fill black
circle 55 32 1.6 fill black
poly 48.5 36 51.5 36 50 38 fill pink
rect 48.3 40 3.4 4 fill white
line 50 40 50 44
line 42 37 32 35
line 42 39 32 41
line 58 37 68 35
line 58 39 68 41
circle 67 60 4 fill white
ellipse 42 69 6 3 fill white
ellipse 58 69 6 3 fill white""",
    "pig": """ellipse 46 42 23 15 fill pink
rect 30 54 5 12 fill pink
rect 56 54 5 12 fill pink
circle 70 36 12 fill pink
poly 63 26 64 16 71 24 fill pink
poly 72 24 80 17 79 28 fill pink
ellipse 77 39 6 4.5 fill pink
circle 75 39 1 fill black
circle 79 39 1 fill black
circle 68 33 1.5 fill black
curve 23 40 16 36 14 42 19 42 14 34 pink 1.5""",
    "spider": """curve 42 36 28 22 16 34
curve 42 40 26 32 14 48
curve 42 44 28 44 20 60
curve 44 48 34 54 32 66
curve 58 36 72 22 84 34
curve 58 40 74 32 86 48
curve 58 44 72 44 80 60
curve 56 48 66 54 68 66
line 50 0 50 26 gray 0.6
circle 50 42 13 fill black
circle 50 28 7 fill black
circle 47 28 1.6 fill white
circle 53 28 1.6 fill white""",
    "butterfly": """ellipse 34 26 15 13 fill purple
ellipse 66 26 15 13 fill purple
ellipse 38 50 11 11 fill pink
ellipse 62 50 11 11 fill pink
circle 33 26 5 fill yellow
circle 67 26 5 fill yellow
ellipse 50 38 3 20 fill black
curve 49 19 45 10 38 7
curve 51 19 55 10 62 7""",
    "snail": """curve 20 60 40 63 62 62 74 56 78 42 tan 8
circle 44 42 18 fill brown
arc 44 42 12 0 300
arc 45 43 7 60 380
line 77 40 74 28
line 81 40 84 28
circle 74 27 1.6 fill black
circle 84 27 1.6 fill black
line 8 66 92 66 green 1.5""",
    "turtle": """ellipse 80 44 9 7 fill lime
ellipse 30 58 6 5 fill lime
ellipse 62 58 6 5 fill lime
poly 20 50 10 54 20 55 fill lime
arc 46 52 27 0 180 fill green
line 19 52 73 52
poly 40 34 52 34 57 43 46 49 35 43
line 40 34 36 28
line 52 34 56 28
line 57 43 68 42
line 35 43 24 42
circle 83 42 1.4 fill black
arc 83 45 4 210 330""",
    "elephant": """ellipse 42 38 24 17 fill gray
rect 24 48 8 20 fill gray
rect 50 48 8 20 fill gray
circle 70 30 13 fill gray
ellipse 60 30 8 12 fill gray
curve 80 34 87 44 86 58 80 62 gray 6
circle 74 26 1.5 fill black
poly 76 40 86 44 77 44 fill white
curve 19 32 12 38 12 46 gray 2""",
    "giraffe": """poly 54 40 62 10 69 11 64 44 fill yellow
ellipse 44 44 19 9 fill yellow
rect 28 48 4 21 fill yellow
rect 36 50 4 19 fill yellow
rect 50 50 4 19 fill yellow
rect 57 47 4 22 fill yellow
ellipse 71 11 9 5 fill yellow
line 66 7 65 2 brown 1.2
line 70 7 71 2 brown 1.2
circle 71 10 1.2 fill black
circle 40 41 2.8 fill brown brown
circle 48 46 2.8 fill brown brown
circle 34 45 2.2 fill brown brown
circle 55 42 2.4 fill brown brown
circle 61 30 2 fill brown brown
circle 64 20 1.8 fill brown brown
curve 26 42 20 48 21 56 brown 1""",
    "owl": """ellipse 50 42 20 26 fill brown
poly 34 26 32 10 46 18 fill brown
poly 66 26 68 10 54 18 fill brown
circle 42 30 8 fill white
circle 58 30 8 fill white
circle 42 30 3 fill black
circle 58 30 3 fill black
poly 47 36 53 36 50 42 fill orange
ellipse 50 53 10 12 fill tan
line 10 69 90 69 brown 3
line 44 67 44 71 orange 2
line 56 67 56 71 orange 2""",
    "penguin": """ellipse 50 42 19 27 fill black
ellipse 50 47 13 20 fill white
circle 44 25 3.2 fill white
circle 56 25 3.2 fill white
circle 44 25 1.3 fill black
circle 56 25 1.3 fill black
poly 46 30 54 30 50 36 fill orange
poly 32 36 22 54 33 50 fill black
poly 68 36 78 54 67 50 fill black
ellipse 42 69 7 2.5 fill orange
ellipse 58 69 7 2.5 fill orange""",
    "whale": """curve 14 40 24 24 44 20 64 26 76 42 84 40 blue 2
poly 12 42 16 32 26 24 42 20 58 23 70 32 78 40 74 52 60 58 34 58 18 54 fill blue
poly 74 44 84 34 80 24 90 28 98 22 94 36 84 50 fill blue
curve 13 46 28 50 40 46
circle 28 38 1.8 fill white
curve 40 19 40 10 32 5 sky 2
curve 42 19 42 10 50 5 sky 2
line 4 64 20 61 36 64 52 61 68 64 84 61 97 64 sky 2""",
    "octopus": """curve 36 40 24 48 26 60 16 64 purple 4
curve 42 44 36 54 38 64 32 70 purple 4
curve 50 46 50 58 52 66 48 72 purple 4
curve 58 44 64 54 62 64 68 70 purple 4
curve 64 40 76 48 74 60 84 64 purple 4
ellipse 50 28 18 20 fill purple purple
circle 44 28 4 fill white
circle 56 28 4 fill white
circle 44 29 1.7 fill black
circle 56 29 1.7 fill black
arc 50 34 5 200 340""",
    "crab": """ellipse 50 46 20 12 fill red
line 34 54 24 64 red 2
line 38 56 30 68 red 2
line 66 54 76 64 red 2
line 62 56 70 68 red 2
line 32 42 20 32 red 3
line 68 42 80 32 red 3
arc 17 25 8 120 420 fill red
arc 83 25 8 120 420 fill red
line 44 36 43 26
line 56 36 57 26
circle 43 25 2.4 fill white
circle 57 25 2.4 fill white
circle 43 25 1 fill black
circle 57 25 1 fill black
arc 50 46 6 200 340""",
    "caterpillar": """circle 18 48 9 fill green
circle 31 44 9 fill lime
circle 44 48 9 fill green
circle 57 44 9 fill lime
circle 72 38 12 fill green
circle 68 36 1.6 fill black
circle 77 36 1.6 fill black
arc 72 40 5 200 340
line 68 27 64 18
line 76 27 80 18
circle 64 17 1.6 fill red
circle 80 17 1.6 fill red
line 18 57 18 62
line 31 53 31 59
line 44 57 44 62
line 57 53 57 59""",
    # ---- food ----
    "apple": """circle 42 42 17 fill red red
circle 58 42 17 fill red red
ellipse 50 50 16 14 fill red red
curve 50 28 50 20 54 13 brown 2
poly 53 19 62 11 71 13 64 21 fill green
curve 32 34 34 30 38 29 white 2""",
    "banana": """poly 20 24 26 40 38 52 54 57 70 54 82 45 85 48 74 61 56 69 36 65 21 50 15 28 fill yellow
poly 15 28 14 20 19 19 20 24 fill brown
curve 20 34 30 52 50 62 70 58 brown 0.6
circle 84 46 1.6 fill brown""",
    "pizza": """poly 16 20 84 20 50 70 fill yellow
curve 14 20 32 13 68 13 86 20 brown 6
circle 36 30 5 fill red
circle 60 31 5 fill red
circle 48 46 5 fill red
line 68 24 72 27 green 1.5
line 46 26 49 23 green 1.5
line 50 58 53 56 green 1.5""",
    "cake": """rect 22 42 56 24 fill pink
rect 30 26 40 16 fill white
curve 30 30 34 35 38 30 42 35 46 30 50 35 54 30 58 35 62 30 66 35 70 30 red 1.5
rect 48 14 4 12 fill sky
poly 50 5 53 11 50 14 47 11 fill orange
line 22 52 78 52 white 2
ellipse 50 67 34 3 fill gray""",
    "ice cream": """poly 36 38 64 38 50 72 fill tan
line 42 38 54 62 brown 0.7
line 50 38 58 52 brown 0.7
line 58 38 46 62 brown 0.7
line 50 38 42 52 brown 0.7
circle 41 31 11 fill pink
circle 59 31 11 fill lime
circle 50 18 11 fill white
circle 50 6 3 fill red""",
    "carrot": """poly 38 26 62 26 50 72 fill orange
curve 50 26 48 14 40 6 green 3
curve 50 26 50 14 50 4 green 3
curve 50 26 52 14 60 6 green 3
line 42 36 49 36 brown 0.8
line 53 44 57 44 brown 0.8
line 46 52 51 52 brown 0.8""",
    "cheese": """poly 14 44 72 22 88 44 fill yellow
rect 14 44 74 22 fill yellow
circle 30 55 5 fill orange
circle 52 52 4 fill orange
circle 70 58 5 fill orange
circle 60 36 3 fill orange""",
    "cherry": """curve 36 48 42 28 58 10 brown 1.5
curve 64 50 64 28 58 10 brown 1.5
circle 34 56 11 fill red
circle 66 58 11 fill red
poly 58 10 72 6 84 14 70 18 fill green
arc 32 54 6 100 170 white 1.5
arc 64 56 6 100 170 white 1.5""",
    "hamburger": """arc 50 32 28 0 180 fill orange
rect 21 32 58 5 fill lime
rect 23 37 54 4 fill red
rect 21 41 58 8 fill brown
rect 23 49 54 11 fill orange
ellipse 40 16 1.5 0.9 fill white
ellipse 52 12 1.5 0.9 fill white
ellipse 62 18 1.5 0.9 fill white
ellipse 48 21 1.5 0.9 fill white""",
    "watermelon": """arc 50 24 36 180 360 fill green
arc 50 24 32 180 360 fill white white
arc 50 24 29 180 360 fill red red
ellipse 38 32 1.2 2 fill black
ellipse 50 32 1.2 2 fill black
ellipse 62 32 1.2 2 fill black
ellipse 44 42 1.2 2 fill black
ellipse 56 42 1.2 2 fill black""",
    "mushroom": """poly 42 40 58 40 62 66 38 66 fill white
arc 50 40 28 0 180 fill red
circle 38 28 4 fill white
circle 54 22 5 fill white
circle 66 32 3.5 fill white
circle 48 34 2.5 fill white
line 20 67 80 67 green 2""",
    "pineapple": """ellipse 50 48 16 21 fill yellow
line 38 36 60 62 brown 0.8
line 46 29 65 50 brown 0.8
line 35 48 50 67 brown 0.8
line 62 36 40 62 brown 0.8
line 54 29 35 50 brown 0.8
line 65 48 50 67 brown 0.8
poly 44 29 34 12 48 20 50 4 52 20 66 12 56 29 fill green""",
    "fried egg": """curve 24 40 28 22 46 20 60 14 74 26 78 44 66 56 50 58 34 60 24 40 fill white
circle 50 38 10 fill yellow orange
arc 47 35 5 100 170 white 1.5
circle 50 38 35 gray 2.5
rect 85 34 14 7 fill gray""",
    # ---- nature ----
    "tree": """rect 45 42 10 26 fill brown
circle 36 34 14 fill green green
circle 64 34 14 fill green green
circle 50 22 16 fill green green
line 14 68 86 68 green 2
circle 40 30 2 fill red
circle 58 24 2 fill red
circle 62 37 2 fill red""",
    "flower": """curve 50 36 51 52 50 72 green 2.5
ellipse 60 56 9 4 fill green
circle 50 13 7 fill pink
circle 61 21 7 fill pink
circle 57 33 7 fill pink
circle 43 33 7 fill pink
circle 39 21 7 fill pink
circle 50 24 6 fill yellow""",
    "sun": """circle 50 37 15 fill yellow orange
line 50 17 50 6 orange 2
line 50 57 50 68 orange 2
line 30 37 18 37 orange 2
line 70 37 82 37 orange 2
line 36 23 28 15 orange 2
line 64 23 72 15 orange 2
line 36 51 28 59 orange 2
line 64 51 72 59 orange 2""",
    "moon": """rect 0 0 100 75 fill blue blue
circle 48 37 22 fill yellow yellow
circle 59 30 20 fill blue blue
circle 80 14 1 fill white white
circle 18 18 1 fill white white
circle 84 52 1 fill white white
circle 14 56 1 fill white white
circle 66 32 1 fill white white""",
    "star": """poly 50 6 58 28 82 28 63 42 70 65 50 51 30 65 37 42 18 28 42 28 fill yellow orange 1.5""",
    "cloud": """circle 34 40 12 fill sky sky
circle 48 32 15 fill sky sky
circle 64 38 13 fill sky sky
rect 32 40 34 12 fill sky sky
circle 36 41 11 fill sky sky""",
    "mountain": """poly 6 66 38 14 68 66 fill gray
poly 44 66 70 28 96 66 fill gray
poly 38 14 29 29 35 27 38 32 42 27 47 29 fill white
poly 70 28 63 38 68 37 71 41 75 36 fill white
line 2 67 98 67 green 2""",
    "fire": """poly 50 6 62 22 68 38 66 54 56 63 44 63 34 54 32 38 40 30 42 20 fill red orange 1.5
poly 50 24 58 38 60 50 54 60 46 60 40 50 43 40 fill orange orange
poly 50 40 54 50 52 59 48 59 46 50 fill yellow yellow
line 26 70 74 60 brown 5
line 26 60 74 70 brown 5""",
    "rain": """circle 34 22 11 fill gray gray
circle 50 16 13 fill gray gray
circle 66 22 11 fill gray gray
rect 34 20 32 13 fill gray gray
line 30 40 27 50 blue 1.5
line 42 40 39 50 blue 1.5
line 54 40 51 50 blue 1.5
line 66 40 63 50 blue 1.5
line 36 56 33 66 blue 1.5
line 48 56 45 66 blue 1.5
line 60 56 57 66 blue 1.5""",
    "rainbow": """arc 50 62 42 0 180 red 4
arc 50 62 38 0 180 orange 4
arc 50 62 34 0 180 yellow 4
arc 50 62 30 0 180 green 4
arc 50 62 26 0 180 blue 4
arc 50 62 22 0 180 purple 4
circle 10 62 7 fill white
circle 20 64 7 fill white
circle 30 63 6 fill white
circle 70 63 6 fill white
circle 80 64 7 fill white
circle 90 62 7 fill white""",
    "cactus": """line 50 66 50 18 green 11
curve 50 48 32 48 30 30 green 6
curve 50 42 68 42 70 24 green 6
line 47 24 45 22 black 0.6
line 53 32 55 30 black 0.6
line 47 40 45 38 black 0.6
line 53 54 55 52 black 0.6
circle 50 11 3 fill pink
line 8 67 92 67 orange 3""",
    "volcano": """poly 14 68 40 28 60 28 86 68 fill brown
poly 40 28 60 28 64 42 57 36 54 50 48 38 42 46 38 33 fill red red
curve 46 26 42 14 34 8 red 2.5
curve 50 26 50 12 50 5 orange 2.5
curve 54 26 58 14 66 8 red 2.5
circle 30 6 3 fill gray gray
circle 70 5 3 fill gray gray""",
    "lightning": """circle 34 18 10 fill gray gray
circle 50 13 12 fill gray gray
circle 66 18 10 fill gray gray
rect 34 16 32 12 fill gray gray
poly 52 28 36 50 48 50 42 72 64 44 52 44 60 28 fill yellow orange""",
    "island": """rect 0 50 100 25 fill sky sky
arc 50 60 30 0 180 fill yellow
rect 0 60 100 15 fill sky sky
curve 52 34 54 22 60 12 brown 3
curve 60 12 48 6 40 14 green 3
curve 60 12 52 14 48 22 green 3
curve 60 12 72 4 80 12 green 3
curve 60 12 70 14 74 24 green 3
circle 12 12 6 fill yellow""",
    "tornado": """ellipse 50 10 32 5 fill gray
ellipse 52 21 25 4 fill gray
ellipse 48 31 19 4 fill gray
ellipse 52 41 13 3 fill gray
ellipse 49 50 9 3 fill gray
ellipse 51 58 6 2.5 fill gray
ellipse 50 66 3 2.5 fill gray
line 4 70 96 70 brown 2
rect 78 40 6 5 fill red
poly 76 40 81 34 86 40 fill brown""",
    # ---- at home ----
    "house": """rect 26 36 48 32 fill tan
poly 20 36 50 10 80 36 fill red
rect 62 12 7 14 fill brown
rect 45 48 11 20 fill brown
circle 53 58 1 fill yellow
rect 30 43 10 10 fill sky
rect 61 43 10 10 fill sky
line 35 43 35 53
line 66 43 66 53
line 8 68 92 68 green 2""",
    "chair": """rect 32 8 6 60 fill brown
rect 32 38 34 6 fill brown
rect 60 44 6 24 fill brown
line 38 14 38 38 brown 2
rect 38 40 28 3 fill tan""",
    "table": """poly 22 26 78 26 90 38 10 38 fill brown
rect 10 38 80 5 fill brown
rect 14 43 5 26 fill brown
rect 81 43 5 26 fill brown
rect 28 43 4 16 fill brown
rect 68 43 4 16 fill brown""",
    "bed": """rect 10 18 5 48 fill brown
rect 85 32 5 34 fill brown
rect 15 44 70 14 fill white
rect 36 40 49 18 fill blue
ellipse 26 40 9 5 fill white""",
    "lamp": """rect 48 30 4 32 fill brown
poly 38 8 62 8 72 32 28 32 fill yellow
ellipse 50 64 16 4 fill brown
line 62 32 62 44
circle 62 45 1.4 fill black
line 22 38 14 44 orange 1.2
line 78 38 86 44 orange 1.2""",
    "key": """circle 24 38 14 fill yellow
circle 24 38 6 fill white
rect 38 35 46 6 fill yellow
rect 70 41 5 9 fill yellow
rect 79 41 5 12 fill yellow""",
    "clock": """circle 50 37 28 fill white black 2.5
line 50 37 50 18 black 2
line 50 37 64 44 black 2
circle 50 37 1.8 fill black
line 50 11 50 14 black 1.5
line 50 60 50 63 black 1.5
line 24 37 27 37 black 1.5
line 73 37 76 37 black 1.5
line 37 15 38 17
line 63 15 62 17
line 28 24 30 25
line 72 24 70 25
line 28 50 30 49
line 72 50 70 49
line 37 59 38 57
line 63 59 62 57""",
    "book": """poly 50 22 14 16 14 58 50 64 fill white
poly 50 22 86 16 86 58 50 64 fill white
line 50 22 50 64 brown 2
line 20 25 44 29 gray 1
line 20 33 44 37 gray 1
line 20 41 44 45 gray 1
line 56 29 80 25 gray 1
line 56 37 80 33 gray 1
line 56 45 80 41 gray 1""",
    "cup": """ellipse 70 38 11 11 black 4
ellipse 70 38 11 11 sky 2.6
poly 30 22 68 22 64 60 34 60 fill sky
ellipse 49 22 19 4 fill brown
curve 42 14 38 9 42 3 gray 1.2
curve 54 14 50 9 54 3 gray 1.2""",
    "candle": """rect 42 28 16 38 fill white
curve 42 34 46 38 48 32 52 40 58 32 gray 1
line 50 28 50 22
ellipse 50 14 5 9 fill orange orange
ellipse 50 17 2.5 5 fill yellow yellow
ellipse 50 67 18 4 fill brown""",
    "umbrella": """arc 50 36 34 0 180 fill red
line 50 36 50 62 brown 2
arc 45 62 5 180 360 brown 2
curve 39 36 42 16 50 2
curve 61 36 58 16 50 2
line 14 10 12 16 blue 1.2
line 88 10 86 16 blue 1.2
line 10 28 8 34 blue 1.2
line 94 28 92 34 blue 1.2""",
    "teapot": """ellipse 48 44 22 18 fill sky
poly 68 40 86 26 88 31 70 52 fill sky
ellipse 25 42 9 11 black 2.5
ellipse 48 27 12 3 fill blue
circle 48 22 3 fill blue
rect 38 61 20 3 fill blue
curve 88 22 92 16 87 10 gray 1.2""",
    # ---- clothes ----
    "hat": """ellipse 50 54 36 7 fill brown
poly 32 53 35 24 44 20 50 23 56 20 65 24 68 53 fill brown
poly 32.5 46 67.5 46 68 53 32 53 fill red""",
    "shirt": """poly 36 14 44 18 56 18 64 14 84 26 76 40 68 35 68 66 32 66 32 35 24 40 16 26 fill blue
arc 50 14 9 200 340 black 1.2
line 32 48 68 48 white 3
line 32 56 68 56 white 3""",
    "glasses": """circle 32 40 13 fill sky black 2.5
circle 68 40 13 fill sky black 2.5
arc 50 40 6 20 160 black 2.5
line 19 37 8 28 black 2.5
line 81 37 92 28 black 2.5""",
    "crown": """poly 22 58 16 22 34 40 50 14 66 40 84 22 78 58 fill yellow orange 1.5
rect 22 56 56 8 fill yellow orange 1.5
circle 16 21 3 fill red
circle 50 13 3 fill red
circle 84 21 3 fill red
circle 36 60 2 fill blue
circle 50 60 2 fill red
circle 64 60 2 fill blue""",
    # ---- places, getting around ----
    "castle": """rect 28 34 44 34 fill gray
rect 16 20 16 48 fill gray
rect 68 20 16 48 fill gray
poly 14 20 24 4 34 20 fill red
poly 66 20 76 4 86 20 fill red
rect 34 28 6 6 fill gray
rect 47 28 6 6 fill gray
rect 60 28 6 6 fill gray
arc 50 56 8 0 180 fill brown
rect 42 56 16 12 fill brown
rect 22 32 4 8 fill black
rect 74 32 4 8 fill black
line 6 68 94 68 green 2""",
    "lighthouse": """poly 40 24 60 24 66 66 34 66 fill white
poly 39 32 61 32 62.3 41 37.7 41 fill red
poly 36.5 49 63.5 49 65 58 35 58 fill red
rect 42 14 16 10 fill yellow
poly 39 14 50 4 61 14 fill red
poly 42 17 8 8 8 28 fill yellow yellow
poly 58 17 92 8 92 28 fill yellow yellow
line 4 68 20 65 36 68 52 65 68 68 84 65 97 68 blue 2.5""",
    "igloo": """arc 50 60 34 0 180 fill sky
line 18 50 82 50
line 23 40 77 40
line 34 30 66 30
line 40 50 40 40
line 60 50 60 40
line 50 40 50 30
line 28 60 28 50
line 72 60 72 50
arc 50 60 11 0 180 fill black
line 4 60 96 60 gray 1.5""",
    "pyramid": """poly 50 12 88 62 12 62 fill yellow
poly 50 12 88 62 62 62 fill orange
line 40 26 56 26 brown 0.7
line 31 38 57 38 brown 0.7
line 22 50 60 50 brown 0.7
circle 14 14 6 fill yellow orange
line 2 63 98 63 brown 2""",
    "tent": """poly 50 14 88 62 12 62 fill green
poly 50 14 60 62 40 62 fill black
line 50 14 50 8 brown 1.5
line 4 63 96 63 brown 2
line 12 62 6 66 gray 1
line 88 62 94 66 gray 1""",
    "windmill": """poly 42 28 58 28 64 68 36 68 fill tan
arc 50 28 8 0 180 fill red
rect 46 56 8 12 fill brown
poly 50 28 54 24 74 4 78 8 fill white
poly 50 28 54 32 74 52 78 48 fill white
poly 50 28 46 24 26 4 22 8 fill white
poly 50 28 46 32 26 52 22 48 fill white
circle 50 28 2.5 fill black
line 8 68 92 68 green 2""",
    "car": """poly 28 38 36 22 62 22 74 38 fill red
rect 12 38 76 16 fill red
poly 33 37 39 25 48 25 48 37 fill sky
poly 51 37 51 25 60 25 68 37 fill sky
circle 28 55 8 fill black
circle 72 55 8 fill black
circle 28 55 3 fill gray
circle 72 55 3 fill gray
circle 86 43 2 fill yellow
line 4 64 96 64 gray 2""",
    "bus": """rect 10 18 80 38 fill yellow
rect 15 24 11 12 fill sky
rect 30 24 11 12 fill sky
rect 45 24 11 12 fill sky
rect 60 24 11 12 fill sky
rect 76 24 10 26 fill sky
line 10 42 74 42 black 1.5
circle 26 57 7 fill black
circle 70 57 7 fill black
circle 26 57 2.5 fill gray
circle 70 57 2.5 fill gray""",
    "boat": """poly 14 48 86 48 74 63 26 63 fill brown
line 50 48 50 10 brown 2
poly 52 12 52 44 78 44 fill white
poly 48 18 48 44 28 44 fill red
line 2 65 18 62 34 65 50 62 66 65 82 62 98 65 blue 2.5""",
    "train": """rect 14 24 24 30 fill red
rect 38 34 40 20 fill green
rect 18 29 14 11 fill sky
rect 64 20 8 14 fill black
poly 78 54 90 54 78 42 fill gray
circle 24 57 7 fill black
circle 44 58 5 fill black
circle 58 58 5 fill black
circle 72 58 5 fill black
circle 70 13 5 fill gray gray
circle 60 8 4 fill gray gray
circle 49 6 3 fill gray gray
line 4 65 96 65 brown 2""",
    "bike": """circle 26 50 15 black 1.6
circle 74 50 15 black 1.6
line 26 50 42 28 68 28 74 50 red 2
line 42 28 50 50 68 28 red 2
line 26 50 50 50 red 2
line 42 28 40 22 black 2
line 35 21 46 21 black 3
line 68 28 66 18 74 16 black 2
circle 50 50 3 fill gray""",
    "rocket": """poly 38 26 50 4 62 26 fill red
rect 38 26 24 30 fill white
circle 50 36 5.5 fill sky
poly 38 42 26 60 38 56 fill red
poly 62 42 74 60 62 56 fill red
poly 42 56 58 56 50 74 fill orange
poly 46 56 54 56 50 66 fill yellow
circle 14 14 1 fill yellow
circle 84 22 1 fill yellow
circle 18 46 1 fill yellow""",
    "hot air balloon": """circle 50 26 22 fill red
ellipse 50 26 10 22 fill yellow
line 36 43 43 58
line 64 43 57 58
line 46 47 47 58
line 54 47 53 58
rect 42 58 16 11 fill brown
circle 14 20 5 fill sky sky
circle 21 18 6 fill sky sky
circle 28 21 4 fill sky sky""",
    "traffic light": """rect 38 6 24 50 fill black
circle 50 15 6.5 fill red
circle 50 31 6.5 fill yellow
circle 50 47 6.5 fill green
rect 47 56 6 16 fill gray""",
    "sailboat": """poly 20 50 80 50 70 62 30 62 fill blue
line 48 50 48 8 brown 1.6
poly 50 8 50 46 80 46 fill white
line 2 64 18 61 34 64 50 61 66 64 82 61 98 64 sky 2.5
circle 14 14 6 fill yellow""",
    # ---- people ----
    "eye": """curve 10 38 28 20 50 14 72 20 90 38 72 54 50 60 28 54 10 38 fill white black 1.5
circle 50 37 15 fill blue
circle 50 37 7 fill black
circle 46 33 2.5 fill white white
line 24 20 18 12 black 1.2
line 38 14 35 6 black 1.2
line 50 13 50 4 black 1.2
line 62 14 65 6 black 1.2
line 76 20 82 12 black 1.2""",
    "heart": """curve 50 67 36 54 22 40 17 27 22 15 34 11 44 15 50 25 56 15 66 11 78 15 83 27 78 40 64 54 50 67 fill red red
curve 26 26 28 20 34 18 white 2""",
    "tooth": """poly 30 20 36 11 44 12 50 15 56 12 64 11 70 20 70 36 65 50 62 66 56 66 53 48 47 48 44 66 38 66 35 50 30 36 fill white black 1.5
arc 42 24 6 100 170 sky 1.5""",
    "clown": """circle 26 30 11 fill red red
circle 74 30 11 fill red red
circle 50 36 22 fill tan
circle 41 30 3 fill white
circle 59 30 3 fill white
circle 41 30 1.3 fill black
circle 59 30 1.3 fill black
arc 50 42 12 190 350 fill white red 2
circle 50 38 5 fill red
poly 40 16 60 16 50 2 fill yellow
poly 50 62 32 56 32 70 fill blue
poly 50 62 68 56 68 70 fill blue""",
    "skeleton": """circle 50 15 11 fill white
circle 46 14 2.6 fill black
circle 54 14 2.6 fill black
line 46 22 54 22
line 50 26 50 50 black 2.5
line 40 32 60 32 black 1.8
line 41 37 59 37 black 1.8
line 43 42 57 42 black 1.8
line 40 32 28 46 black 1.8
line 60 32 72 46 black 1.8
line 42 50 58 50 black 2.5
line 43 50 38 71 black 1.8
line 57 50 62 71 black 1.8""",
    # ---- play and things ----
    "ball": """circle 50 38 26 fill red
curve 50 12 36 38 50 64 white 2
curve 50 12 64 38 50 64 white 2
line 24 38 76 38 white 2""",
    "balloon": """ellipse 50 26 17 21 fill red
poly 47 47 53 47 50 43 fill red
curve 50 47 46 56 54 62 49 73
curve 41 20 42 14 47 11 white 2""",
    "kite": """poly 60 6 80 26 56 50 40 22 fill red
line 60 6 56 50
line 40 22 80 26
curve 56 50 48 60 40 54 32 64 18 66 blue 1.2
poly 44 54 40 60 46 60 fill yellow
poly 30 60 28 67 35 65 fill yellow""",
    "drum": """rect 24 32 52 26 fill red
ellipse 50 58 26 7 fill red
rect 24.5 50 51 8 fill red red
ellipse 50 32 26 7 fill white
line 24 34 37 62 50 39 63 62 76 34 yellow 1.2
line 40 28 18 8 brown 2
line 60 28 82 8 brown 2
circle 18 8 2 fill brown
circle 82 8 2 fill brown""",
    "dice": """poly 28 26 44 12 78 12 64 26 fill white
poly 64 26 78 12 78 46 64 62 fill gray
rect 28 26 36 36 fill white
circle 35 33 2.8 fill black
circle 57 33 2.8 fill black
circle 46 44 2.8 fill black
circle 35 55 2.8 fill black
circle 57 55 2.8 fill black
circle 71 37 2.4 fill black
circle 53 19 2 fill black""",
    "robot": """rect 34 10 32 22 fill gray
line 50 10 50 4 black 1.5
circle 50 4 2 fill red
circle 43 20 3.5 fill yellow
circle 57 20 3.5 fill yellow
line 42 28 58 28 black 1.5
rect 30 34 40 24 fill gray
rect 42 40 16 9 fill sky
rect 20 36 8 20 fill gray
rect 72 36 8 20 fill gray
rect 35 58 9 13 fill gray
rect 56 58 9 13 fill gray""",
    "guitar": """circle 28 52 15 fill orange
circle 43 40 11 fill orange
poly 43 36 80 7 84 12 48 42 fill brown
circle 38 45 5 fill black
line 26 54 82 9 white 0.6
rect 79 3 9 8 fill brown""",
    "pencil": """poly 24 50 66 8 76 18 34 60 fill yellow
poly 24 50 34 60 18 66 fill tan
poly 20.5 60 24 63.5 18 66 fill black
poly 66 8 72 3 81 12 76 18 fill pink""",
    "scissors": """line 40 46 72 8 gray 4
line 60 46 28 8 gray 4
circle 50 34 2 fill black
circle 34 56 9 red 4
circle 66 56 9 red 4""",
    "hammer": """rect 46 24 8 46 fill brown
rect 30 10 34 15 fill gray
poly 64 10 78 14 64 19 fill gray""",
    "gift": """rect 24 30 52 36 fill red
rect 20 22 60 10 fill red
rect 46 22 8 44 fill yellow
ellipse 40 15 9 6 yellow 3
ellipse 60 15 9 6 yellow 3
circle 50 20 3 fill yellow""",
    "ladder": """line 38 6 32 70 brown 3
line 62 6 68 70 brown 3
line 37 16 63 16 brown 2.5
line 36 27 64 27 brown 2.5
line 35 38 65 38 brown 2.5
line 34 49 66 49 brown 2.5
line 33 60 67 60 brown 2.5""",
    "flag": """line 24 6 24 70 brown 2.5
poly 25 8 80 12 74 24 80 38 25 36 fill red
circle 48 23 6 fill white white""",
    "magnet": """arc 50 32 26 180 360 red 11
rect 18.5 14 11 18 fill red red
rect 70.5 14 11 18 fill red red
rect 18.5 8 11 9 fill gray gray
rect 70.5 8 11 9 fill gray gray
line 36 6 42 12 orange 1.2
line 50 4 50 12 orange 1.2
line 64 6 58 12 orange 1.2""",
    "hourglass": """poly 32 12 68 12 52 37 68 62 32 62 48 37 fill white
poly 39 24 61 24 51 36 49 36 fill yellow yellow
poly 50 50 64 61 36 61 fill yellow yellow
line 50 36 50 52 yellow 1
rect 27 6 46 6 fill brown
rect 27 62 46 6 fill brown""",
    # ---- stories ----
    "ghost": """poly 30 66 30 32 34 20 42 12 50 10 58 12 66 20 70 32 70 66 63 59 56 66 50 59 44 66 37 59 fill white black 1.5
ellipse 43 28 3 4.5 fill black
ellipse 57 28 3 4.5 fill black
ellipse 50 41 4 5 fill black""",
    "snowman": """circle 50 56 15 fill white
circle 50 33 11 fill white
circle 50 16 8 fill white
rect 43 2 14 7 fill black
line 38 9 62 9 black 2
circle 47 15 1 fill black
circle 53 15 1 fill black
poly 50 17 60 19 50 20 fill orange
circle 50 31 1 fill black
circle 50 37 1 fill black
line 40 32 24 22 brown 1.5
line 60 32 76 22 brown 1.5
line 8 71 92 71 sky 2""",
    "alien": """line 42 14 36 3 green 1.5
line 58 14 64 3 green 1.5
circle 36 3 2 fill lime
circle 64 3 2 fill lime
ellipse 50 28 17 19 fill lime
ellipse 42 27 4.5 7 fill black
ellipse 58 27 4.5 7 fill black
arc 50 38 4 200 340
rect 42 47 16 16 fill lime
line 42 50 30 60 lime 3
line 58 50 70 60 lime 3
line 46 63 44 72 lime 3
line 54 63 56 72 lime 3""",
    "ufo": """poly 34 44 66 44 82 72 18 72 fill yellow yellow
arc 50 30 16 0 180 fill sky
ellipse 50 34 34 9 fill gray
circle 26 35 2.5 fill red
circle 42 38 2.5 fill green
circle 58 38 2.5 fill red
circle 74 35 2.5 fill green
circle 12 10 1 fill black
circle 88 14 1 fill black""",
    "magic wand": """line 20 66 60 26 black 4
line 54 32 60 26 white 4
poly 68 4 72 14 83 14 74 21 78 32 68 25 58 32 62 21 53 14 64 14 fill yellow orange
line 88 30 94 34 purple 1.5
line 86 6 92 2 purple 1.5
line 48 8 44 4 purple 1.5""",
    # ---- hard words ----
    "padlock": """arc 50 32 14 0 180 gray 5
line 36 32 36 40 gray 5
line 64 32 64 40 gray 5
rect 28 38 44 30 fill yellow
circle 50 49 4 fill black
poly 48 50 52 50 54 60 46 60 fill black""",
    "thermometer": """line 50 10 50 54 black 11
line 50 10 50 54 white 9
circle 50 60 9 fill red
line 50 26 50 56 red 4
line 58 16 63 16 black 1
line 58 24 63 24 black 1
line 58 32 63 32 black 1
line 58 40 63 40 black 1""",
    "parachute": """arc 50 32 32 0 180 fill orange
arc 28.7 32 10.7 0 180 fill white
arc 50 32 10.7 0 180 fill white
arc 71.3 32 10.7 0 180 fill white
line 18 32 47 54 black 0.7
line 39 32 49 54 black 0.7
line 61 32 51 54 black 0.7
line 82 32 53 54 black 0.7
circle 50 54 3.5 fill tan
line 50 58 50 65 blue 3
line 50 65 45 72 blue 2
line 50 65 55 72 blue 2""",
    "spider web": """line 50 37 50 3 gray 1
line 50 37 50 71 gray 1
line 50 37 12 37 gray 1
line 50 37 88 37 gray 1
line 50 37 24 12 gray 1
line 50 37 76 12 gray 1
line 50 37 24 62 gray 1
line 50 37 76 62 gray 1
poly 50 27 57 30 61 37 57 44 50 47 43 44 39 37 43 30 gray 0.8
poly 50 18 64 24 71 37 64 50 50 56 36 50 29 37 36 24 gray 0.8
poly 50 8 71 17 82 37 71 57 50 66 29 57 18 37 29 17 gray 0.8
circle 64 24 3 fill black
line 60 21 68 27 black 0.8
line 60 27 68 21 black 0.8""",
    "iceberg": """rect 0 28 100 47 fill blue blue
poly 34 28 42 10 52 16 60 6 70 28 fill white
poly 34 28 70 28 84 44 72 66 52 72 30 62 18 42 fill sky
line 42 10 48 28 gray 0.8
line 60 6 58 28 gray 0.8
line 0 28 100 28 white 1.5""",
    "unicycle": """circle 50 52 18 black 2.5
line 50 52 50 22 red 3
line 50 52 50 34 gray 0.6
line 50 52 68 52 gray 0.6
line 50 52 32 52 gray 0.6
line 50 52 50 70 gray 0.6
line 50 52 63 39 gray 0.6
line 50 52 37 65 gray 0.6
curve 40 18 50 22 60 18 black 4
line 50 52 56 58 black 1.5
line 53 59 60 59 black 2.5""",
    "waffle": """circle 50 38 30 fill orange brown 2
line 36 13 36 63 brown 1.6
line 45 9 45 67 brown 1.6
line 55 9 55 67 brown 1.6
line 64 13 64 63 brown 1.6
line 24 24 76 24 brown 1.6
line 21 33 79 33 brown 1.6
line 21 43 79 43 brown 1.6
line 24 52 76 52 brown 1.6
rect 44 31 12 10 fill yellow""",
    "gingerbread man": """line 50 32 26 32 brown 9
line 50 32 74 32 brown 9
line 50 48 38 66 brown 10
line 50 48 62 66 brown 10
ellipse 50 40 10 14 fill brown brown
circle 50 17 11 fill brown brown
circle 46 15 1.4 fill white white
circle 54 15 1.4 fill white white
arc 50 18 5 200 340 white 1.2
circle 50 33 1.6 fill red
circle 50 40 1.6 fill green
circle 50 47 1.6 fill red
line 25 29 25 35 white 1.2
line 75 29 75 35 white 1.2""",
    "ferris wheel": """line 50 34 34 71 gray 2.5
line 50 34 66 71 gray 2.5
circle 50 34 26 black 1.5
line 50 8 50 60 gray 1
line 24 34 76 34 gray 1
line 32 16 68 52 gray 1
line 68 16 32 52 gray 1
rect 46 6 8 6 fill red
rect 72 32 8 6 fill yellow
rect 46 58 8 6 fill green
rect 20 32 8 6 fill blue
rect 64 14 8 6 fill orange
rect 64 50 8 6 fill purple
rect 28 50 8 6 fill pink
rect 28 14 8 6 fill sky
line 20 71 80 71 green 2""",
}

# for a word nobody has a drawing for: something of its kind, so that a computer that takes over a seat isn't stuck
STAND_INS = {"Animals": "cat", "Food and drink": "cake", "Nature": "tree", "At home": "house", "Clothes": "shirt", "Places": "house", "Getting around": "car",
             "People and jobs": "clown", "Music, sport and toys": "ball", "Things": "gift", "Stories": "ghost", "Doing things": "clown"}
