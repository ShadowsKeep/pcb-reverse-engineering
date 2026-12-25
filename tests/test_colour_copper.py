"""The mask's colour is measured, and copper is told from bare board also where a lamp shines on it."""

import unittest

import numpy as np

from base import Project

MASKS = {"green": (20, 80, 45), "blue": (18, 45, 105), "red": (120, 22, 25), "purple": (70, 25, 95)}


class Colour(Project):
    def sample(self, rgb, seed=1):
        r = np.random.default_rng(seed)
        light = r.uniform(0.6, 1.5, (4000, 1))
        return np.clip(np.array(rgb) * light + r.normal(0, 3, (4000, 3)), 0, 255)

    def test_each_mask_colour_is_named_and_recognised_in_light_and_shade(self):
        K = self.load("colour")
        for name, rgb in MASKS.items():
            with self.subTest(name):
                got = K.measure(self.sample(rgb))
                self.assertEqual(K.name(got), name)
                for light in (0.6, 1.0, 1.8):
                    self.assertTrue(K.is_mask(np.array(rgb) * light, got))
                for other in ((230, 230, 230), (190, 185, 175), (20, 20, 20), (200, 150, 60)):
                    self.assertFalse(K.is_mask(np.array(other, float), got), other)

    def test_black_white_and_grey_boards_are_refused_in_plain_words(self):
        K = self.load("colour")
        for rgb in ((25, 25, 26), (235, 235, 230), (120, 120, 122)):
            with self.assertRaises(K.NoColour) as e:
                K.measure(self.sample(rgb))
            self.assertIn("black, white or grey", str(e.exception))

    def test_the_colour_can_be_given_in_board_json(self):
        self.write("board.json", '{"width_mm": 20, "height_mm": 15, "mask_rgb": [18, 45, 105]}')
        K = self.load("colour")
        self.assertEqual(K.name(K.of_board()), "blue")


class Copper(Project):
    """A drawn 20 x 15 mm side: some traces and one wide area, copper 1.45 times as light as bare board."""

    def picture(self, light=None):
        self.C = C = self.load("copper")
        H, W = int(19 * C.PP), int(24 * C.PP)
        copper = np.zeros((H, W), bool)

        def box(x0, y0, x1, y1):
            copper[int(C.px(y0)):int(C.px(y1)), int(C.px(x0)):int(C.px(x1))] = True
        for k in range(8):
            box(1, 1 + 0.9 * k, 12 + 0.7 * k, 1.25 + 0.9 * k)
        box(2, 9.5, 11, 13.5)
        for k in range(5):
            box(13 + 1.1 * k, 8.5, 13.25 + 1.1 * k, 14)
        rgb = np.array(MASKS["green"], np.float32) * np.where(copper, 1.45, 1.0)[..., None]
        if light is not None:
            yy, xx = np.mgrid[0:H, 0:W]
            rgb = rgb * light(xx / C.PP - 2, yy / C.PP - 2)[..., None]
        rgb = np.clip(rgb + np.random.default_rng(2).normal(0, 1.5, rgb.shape), 0, 255).astype(np.uint8)
        inside = np.zeros((H, W), bool)
        inside[int(C.px(0)):int(C.px(15)), int(C.px(0)):int(C.px(20))] = True
        return rgb, inside, copper

    def right(self, light=None):
        rgb, inside, copper = self.picture(light)
        from PIL import Image, ImageFilter
        im = Image.fromarray(rgb).filter(ImageFilter.GaussianBlur(1.2))
        K = self.load("colour")
        got, _, side = self.C.find(im, inside, K.measure(np.array(MASKS["green"], float) * np.ones((50, 3))))
        S = self.load("shapes")
        middle = S.shrink(inside, 41) & ~(S.grow(copper, 7) & ~S.shrink(copper, 7))      # not the soft edges
        return (got == copper)[middle].mean(), got[middle & ~copper].mean(), side

    def test_in_even_light(self):
        right, false, side = self.right()
        self.assertGreater(right, 0.985)
        self.assertGreater(side.clear, 7)

    def test_under_a_lamp_that_shines_brighter_than_copper(self):
        """The glow makes bare board twice as light as copper elsewhere: only the steps still tell them apart."""
        def lamp(x, y):
            return 1 + 1.3 * np.exp(-((x - 9) ** 2 + (y - 6) ** 2) / 18)
        right, false, _ = self.right(lamp)
        self.assertGreater(right, 0.97)
        self.assertLess(false, 0.03)

    def test_two_photos_with_other_light_meet_at_a_block_edge(self):
        right, false, _ = self.right(lambda x, y: np.where(x < 10, 1.0, 1.6))
        self.assertGreater(right, 0.97)
        self.assertLess(false, 0.03)

    PINS = [2 + 0.65 * k for k in range(14)]

    def pins_at_an_edge(self, near, left, right, noise=4.0, glare=0.0):
        """The map of a row of pins beside the line between two blocks, each with a trace across it. left, right: the
        light of each block. glare: a lamp's reflection in the left one. Returns the copper and how clear it is."""
        self.C = C = self.load("copper")
        from PIL import Image, ImageFilter
        K, scale = self.load("colour"), 100                # the map as it is saved, at more pixels than are used
        H, W, green = 19 * scale, 24 * scale, np.array(MASKS["green"], np.float32)
        rgb = np.ones((H, W, 3), np.float32) * green

        def paint(x0, y0, x1, y1, colour):
            rgb[int((y0 + 2) * scale):int((y1 + 2) * scale), int((x0 + 2) * scale):int((x1 + 2) * scale)] = colour
        for y in self.PINS:
            paint(5, y - 0.1, 15, y + 0.1, green * 1.45)
            paint(*((8.2, y - 0.2, 9.5, y + 0.2) if near == "left" else (10.5, y - 0.2, 11.8, y + 0.2)), (175, 178, 172))
        rgb[:, :12 * scale] *= left
        rgb[:, 12 * scale:] *= right
        yy, xx = np.mgrid[0:H, 0:12 * scale] / scale - 2
        rgb[:, :12 * scale] += glare * np.exp(-((xx - 9) ** 2 + (yy - 6) ** 2) / 8)[..., None]
        rgb = np.clip(rgb + np.random.default_rng(2).normal(0, noise, rgb.shape), 0, 255).astype(np.uint8)
        whole = Image.fromarray(rgb)                       # each block comes from a photo of its own
        for x0, x1 in ((0, 12 * scale), (12 * scale, W)):
            whole.paste(whole.crop((x0, 0, x1, H)).filter(ImageFilter.GaussianBlur(2)), (x0, 0))
        whole.save(self.path("map.jpg"), quality=88)
        im = C.picture("top", self.path("map.jpg"))
        inside = np.zeros(im.size[::-1], bool)
        inside[int(C.px(0)):int(C.px(15)), int(C.px(0)):int(C.px(20))] = True
        got, _, side = C.find(im, inside, K.measure(np.array(MASKS["green"], float) * np.ones((50, 3))))
        return got, side.clear

    def across(self, got, y):
        """How much of a way from one side of the line to the other is copper."""
        px = self.C.px
        return got[int(px(y)), int(px(9.6)):int(px(10.4))].mean()

    def test_the_jump_in_light_at_a_block_edge_is_not_copper(self):
        for left, right, near in ((1.0, 1.0, "left"), (2.2, 1.0, "left"), (1.0, 2.2, "left"), (2.2, 1.0, "right"), (1.0, 2.2, "right")):
            with self.subTest(left=left, right=right, pins=near):
                got, _ = self.pins_at_an_edge(near, left, right)
                self.assertLess(max(self.across(got, y + 0.325) for y in self.PINS[:-1]), 0.05, "copper between two pins")
                self.assertGreater(min(self.across(got, y) for y in self.PINS), 0.8, "a trace is lost at the edge")

    def test_in_glare_the_strip_beside_a_row_of_pins_is_not_filled(self):
        got, clear = self.pins_at_an_edge("left", 1.3, 0.8, noise=16, glare=90)
        self.assertLess(clear, self.C.PLAIN, "this picture is meant to be poor")
        px = self.C.px
        strip = [got[int(px(y + 0.325)), int(px(9.55)):int(px(9.95))].mean() for y in self.PINS[:-1]]
        self.assertLess(np.mean(strip), 0.1)


if __name__ == "__main__":
    unittest.main()
