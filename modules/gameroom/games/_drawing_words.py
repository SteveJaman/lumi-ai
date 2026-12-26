"""The words of the drawing game: category -> easy, medium and hard ones. "sofa/couch": both are right, the first is shown."""

from __future__ import annotations

from typing import Dict, List, NamedTuple, Tuple

LISTS = {
    "Animals": (
        "cat, dog, fish, bird, snake, duck, rabbit/bunny, mouse, pig, cow, bee, spider, butterfly, snail, turtle/tortoise, elephant, giraffe, owl, penguin, sheep",
        "whale, octopus, crab, frog, horse, lion, bat, shark, ladybug/ladybird, caterpillar, hedgehog, crocodile/alligator, camel, dolphin, monkey, fox, swan, jellyfish, ant, parrot, starfish",
        "kangaroo, squirrel, peacock, flamingo, ostrich, chameleon, seahorse, beaver, scorpion, lobster, anteater, walrus, sloth, porcupine, hummingbird, armadillo"),
    "Food and drink": (
        "apple, banana, pizza, egg, cake, ice cream, carrot, cheese, bread, cherry/cherries, lemon, candy/sweet, cookie/biscuit, grapes, pear",
        "hamburger/burger, hot dog, watermelon, mushroom, pineapple, donut/doughnut, corn, strawberry, french fries/fries/chips, sandwich, popcorn, cup of tea/tea, lollipop, pancakes/pancake, sushi, pumpkin, onion",
        "spaghetti/pasta, avocado, fried egg, milkshake, broccoli, gingerbread man, birthday cake, coconut, pretzel, taco, chili pepper/chilli, soup, waffle, honey"),
    "Nature": (
        "tree, flower, sun, moon, star, cloud, leaf, rain, mountain, grass, fire",
        "rainbow, cactus, island, volcano, lightning, river, beach, palm tree, waterfall, wave, forest, cave, rose, sunflower, snowflake",
        "tornado, desert, sunrise/sunset, iceberg, earthquake, swamp, coral reef, bonsai, canyon, full moon, spider web/cobweb"),
    "At home": (
        "house, chair, table, bed, door, window, lamp, cup/mug, key, clock, book, spoon, fork, bottle, candle, box",
        "sofa/couch, stairs, bathtub/bath, teapot, toothbrush, pillow, mirror, television/tv, fridge/refrigerator, broom, frying pan, toilet, shower, bookshelf, fireplace, light bulb",
        "washing machine, chimney, doorbell, chandelier, bunk bed, vacuum cleaner, toaster, rocking chair, alarm clock, welcome mat, ironing board, coat hanger, doghouse/kennel"),
    "Clothes": (
        "hat, shoe, sock, dress, shirt, glasses, button, pants/trousers, ring",
        "scarf, glove, boot, crown, tie, umbrella, backpack, belt, bikini, necklace, slippers, sunglasses, mittens, bow tie",
        "high heels, zipper, overalls, sandals/flip-flops, raincoat, top hat, wedding dress, earrings, pajamas, apron"),
    "Places": (
        "castle, school, farm, tent, bridge, church, road, park",
        "lighthouse, windmill, igloo, pyramid, hospital, skyscraper, playground, zoo, airport, barn, museum, restaurant, swimming pool, well, tower",
        "haunted house, tree house, gas station, train station, library, harbor, prison, cinema/movie theater, maze/labyrinth, roundabout, bakery, circus, ferris wheel"),
    "Getting around": (
        "car, boat, bus, train, bike/bicycle, airplane/plane, truck, rocket, wheel",
        "helicopter, submarine, tractor, sailboat, hot air balloon, traffic light, motorcycle/motorbike, skateboard, ambulance, anchor, fire truck/fire engine, canoe, taxi, sled/sleigh, scooter",
        "cable car, parachute, bulldozer, race car, wheelchair, roller skates, shopping cart, unicycle, hovercraft, stop sign, caravan/camper, cruise ship"),
    "People and jobs": (
        "baby, eye, hand, nose, foot, ear, tooth, king, clown, heart, mouth",
        "queen, pirate, doctor, police officer/policeman, chef/cook, farmer, skeleton, ballerina, firefighter/fireman, cowboy, soldier, teacher, astronaut, mustache/moustache, beard, painter",
        "dentist, magician, lifeguard, scuba diver/diver, detective, hairdresser, mail carrier/mailman/postman, photographer, juggler, waiter, scientist, twins, bodybuilder"),
    "Music, sport and toys": (
        "ball, kite, balloon, drum, swing, doll, dice/die, soccer/football, robot, guitar",
        "basketball, tennis, piano, trumpet, slide, puzzle/jigsaw, yo-yo, bowling, teddy bear, fishing, swimming, chess, violin, medal, trophy, dartboard/darts, skiing, seesaw",
        "rubber duck, roller coaster, saxophone, ice skating, boxing, archery, surfing, trampoline, jump rope/skipping rope, golf, harp, playing cards, merry-go-round/carousel, harmonica, accordion, sandcastle"),
    "Things": (
        "pencil, scissors, hammer, bell, flag, phone/telephone, letter, camera, ladder, saw, gift/present, bucket",
        "computer, magnet, paintbrush, map, battery, rope, radio, microphone, headphones, glue, shovel/spade, screwdriver, treasure chest, magnifying glass, calculator, envelope, suitcase, globe",
        "microscope, telescope, hourglass, compass, stapler, fire extinguisher, paper clip, flashlight/torch, calendar, thermometer, satellite, wallet, padlock, mousetrap, wheelbarrow, parking meter"),
    "Stories": (
        "ghost, witch, dragon, snowman, monster, angel, princess, fairy",
        "mermaid, unicorn, wizard, vampire, alien, ufo/flying saucer, zombie, santa claus/santa/father christmas, magic wand, treasure map, knight, giant, scarecrow",
        "werewolf, genie, time machine, frankenstein, cyclops, medusa, phoenix, sea monster, magic carpet/flying carpet, tooth fairy, invisible man, minotaur, easter bunny"),
    "Doing things": (
        "sleeping, crying, running, eating, reading, jumping",
        "dancing, singing, sneezing, climbing, cooking, laughing, painting, shaving, fighting, washing hands, waving, kissing",
        "daydreaming, sleepwalking, hitchhiking, proposing, sunbathing, hiccups, tickling, eavesdropping, falling asleep, tightrope walking, blowing bubbles, camping"),
}


class Word(NamedTuple):
    word: str
    category: str
    level: int                                    # 0 easy, 1 medium, 2 hard
    also: Tuple[str, ...]                         # other right answers


WORDS: Dict[str, Word] = {}
for _category, _levels in LISTS.items():
    for _n, _row in enumerate(_levels):
        for _x in _row.split(","):
            _all = [y.strip() for y in _x.split("/")]
            WORDS[_all[0]] = Word(_all[0], _category, _n, tuple(_all[1:]))


def by_category(name: str) -> List[Word]:
    return [w for w in WORDS.values() if w.category == name]
