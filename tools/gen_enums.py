"""Writes `src/enums.dz` and `src/enums_test.dz` from SDL's headers.

Each enum below names the C constants it is made of, by the enum that declares them or by
a prefix of `#define`s. Their names come from the header and their values from SDL itself:
a C program printing each one is compiled against the headers and run, so no value here is
written by hand. Run it again on a new SDL with the headers `dz` installed:

    python3 tools/gen_enums.py build/cmake/sdl2/Debug/install/include/SDL2

`enums_test.dz` then holds every variant to SDL's value, through the header, on each system.
"""

import os
import re
import subprocess
import sys
import textwrap
import tempfile

# (Dazzle name, backing, flags, where the constants are, prefix left off, doc, options)
# where: ("enum", "SDL_Scancode") the members of that typedef'd enum, or ("define", "SDL_HAT_")
# every `#define` starting so. Options: skip (C names left out), rename (C name -> variant).
ENUMS = [
    ("InitFlags", "u32", True, ("define", "SDL_INIT_"), "SDL_INIT_",
     "The subsystems `init` starts, `.{ .VIDEO, .AUDIO }`.",
     {"skip": ["SDL_INIT_EVERYTHING", "SDL_INIT_NOPARACHUTE"]}),
    ("Scancode", "i32", False, ("enum", "SDL_Scancode"), "SDL_SCANCODE_",
     "A key by where it is on a US keyboard, whatever the layout says it is: `W` is the key "
     "above `S` on every keyboard. What the key types is its `Keycode`.",
     {"skip": ["SDL_NUM_SCANCODES"], "digits": "DIGIT_"}),
    ("KeyMod", "u16", True, ("enum", "SDL_Keymod"), "KMOD_",
     "The modifier keys held, each side apart: `mods.has(.LCTRL) || mods.has(.RCTRL)` is "
     "either Ctrl.",
     {"skip": ["KMOD_NONE", "KMOD_CTRL", "KMOD_SHIFT", "KMOD_ALT", "KMOD_GUI",
               "KMOD_RESERVED"]}),
    ("WindowFlags", "u32", True, ("enum", "SDL_WindowFlags"), "SDL_WINDOW_",
     "How a window is made and what it is: `.{ .RESIZABLE, .OPENGL }`. Fullscreen at the "
     "desktop's size is `Window::set_fullscreen(.DESKTOP)`, since SDL's flag for it is two "
     "bits.",
     {"skip": ["SDL_WINDOW_FULLSCREEN_DESKTOP", "SDL_WINDOW_INPUT_GRABBED"]}),
    ("WindowEventId", "u8", False, ("enum", "SDL_WindowEventID"), "SDL_WINDOWEVENT_",
     "What happened to a window, in a `WindowEvent`.", {}),
    ("DisplayEventId", "u8", False, ("enum", "SDL_DisplayEventID"), "SDL_DISPLAYEVENT_",
     "What happened to a display, in a `DisplayEvent`.", {}),
    ("DisplayOrientation", "i32", False, ("enum", "SDL_DisplayOrientation"),
     "SDL_ORIENTATION_", "Which way a display is turned.", {}),
    ("FlashOperation", "i32", False, ("enum", "SDL_FlashOperation"), "SDL_FLASH_",
     "How `Window::flash` draws the user's eye.", {}),
    ("GlAttr", "i32", False, ("enum", "SDL_GLattr"), "SDL_GL_",
     "An OpenGL context's property, set by `gl_set_attribute` before the window is made.",
     {}),
    ("GlProfile", "i32", False, ("enum", "SDL_GLprofile"), "SDL_GL_CONTEXT_PROFILE_",
     "The OpenGL profile `GlAttr::CONTEXT_PROFILE_MASK` asks for.", {}),
    ("GlContextFlag", "i32", True, ("enum", "SDL_GLcontextFlag"), "SDL_GL_CONTEXT_",
     "`GlAttr::CONTEXT_FLAGS`'s flags.", {"strip_suffix": "_FLAG"}),
    ("RendererFlags", "u32", True, ("enum", "SDL_RendererFlags"), "SDL_RENDERER_",
     "How a `Renderer` draws: `.{ .ACCELERATED, .PRESENTVSYNC }`.", {}),
    ("TextureAccess", "i32", False, ("enum", "SDL_TextureAccess"), "SDL_TEXTUREACCESS_",
     "How a texture's pixels are changed: never, by `lock`, or by drawing to it.", {}),
    ("ScaleMode", "i32", False, ("enum", "SDL_ScaleMode"), "SDL_ScaleMode", "How a texture is "
     "filtered when it is drawn at another size.", {"case": "upper"}),
    ("Flip", "i32", True, ("enum", "SDL_RendererFlip"), "SDL_FLIP_",
     "Which ways `Renderer::copy_ex` mirrors a texture.", {"skip": ["SDL_FLIP_NONE"]}),
    ("BlendMode", "i32", False, ("enum", "SDL_BlendMode"), "SDL_BLENDMODE_",
     "How what is drawn is mixed with what is there.", {}),
    ("PixelFormat", "u32", False, ("enum", "SDL_PixelFormatEnum"), "SDL_PIXELFORMAT_",
     "How a pixel is laid out in memory. `RGBA32` and its kind name the bytes in order, "
     "whatever the machine's byte order.", {}),
    ("SystemCursor", "i32", False, ("enum", "SDL_SystemCursor"), "SDL_SYSTEM_CURSOR_",
     "A cursor the system draws.", {"skip": ["SDL_NUM_SYSTEM_CURSORS"]}),
    ("MouseButton", "u8", False, ("define", "SDL_BUTTON_"), "SDL_BUTTON_",
     "A mouse button.", {"only": ["SDL_BUTTON_LEFT", "SDL_BUTTON_MIDDLE", "SDL_BUTTON_RIGHT",
                                  "SDL_BUTTON_X1", "SDL_BUTTON_X2"]}),
    ("MouseButtons", "u32", True, ("define", "SDL_BUTTON_"), "SDL_BUTTON_",
     "The mouse buttons held, as `mouse_state` and a motion event give them.",
     {"only": ["SDL_BUTTON_LMASK", "SDL_BUTTON_MMASK", "SDL_BUTTON_RMASK", "SDL_BUTTON_X1MASK",
               "SDL_BUTTON_X2MASK"], "strip_suffix": "MASK",
      "rename": {"L": "LEFT", "M": "MIDDLE", "R": "RIGHT"}}),
    ("MouseWheelDirection", "u32", False, ("enum", "SDL_MouseWheelDirection"),
     "SDL_MOUSEWHEEL_", "Whether a wheel event's numbers are as the user turned it, or "
     "flipped by the system's \"natural\" scrolling.", {}),
    ("Hat", "u8", True, ("define", "SDL_HAT_"), "SDL_HAT_",
     "Which ways a joystick's hat is pushed; none of them is centred.",
     {"skip": ["SDL_HAT_CENTERED", "SDL_HAT_RIGHTUP", "SDL_HAT_RIGHTDOWN", "SDL_HAT_LEFTUP",
               "SDL_HAT_LEFTDOWN"]}),
    ("JoystickType", "i32", False, ("enum", "SDL_JoystickType"), "SDL_JOYSTICK_TYPE_",
     "What kind of device a joystick is.", {}),
    ("PowerLevel", "i32", False, ("enum", "SDL_JoystickPowerLevel"), "SDL_JOYSTICK_POWER_",
     "How charged a joystick's battery is.", {"skip": ["SDL_JOYSTICK_POWER_MAX"]}),
    ("ControllerType", "i32", False, ("enum", "SDL_GameControllerType"),
     "SDL_CONTROLLER_TYPE_", "Which controller a game controller is.",
     {"skip": ["SDL_CONTROLLER_TYPE_MAX"]}),
    ("ControllerButton", "i32", False, ("enum", "SDL_GameControllerButton"),
     "SDL_CONTROLLER_BUTTON_", "A game controller's button, by where it is on an Xbox "
     "controller: `A` is the bottom face button on every controller.",
     {"skip": ["SDL_CONTROLLER_BUTTON_MAX"]}),
    ("ControllerAxis", "i32", False, ("enum", "SDL_GameControllerAxis"),
     "SDL_CONTROLLER_AXIS_", "A game controller's stick axis or trigger.",
     {"skip": ["SDL_CONTROLLER_AXIS_MAX"]}),
    ("SensorType", "i32", False, ("enum", "SDL_SensorType"), "SDL_SENSOR_",
     "A sensor a game controller may have.", {}),
    ("AudioFormat", "u16", False, ("define", "AUDIO_"), "AUDIO_",
     "How an audio sample is stored: `LSB` little-endian, the byte order of every system "
     "Dazzle builds for, `MSB` big-endian.", {"skip": ["AUDIO_ALLOW_FREQUENCY_CHANGE", "AUDIO_ALLOW_FORMAT_CHANGE",
                                 "AUDIO_ALLOW_CHANNELS_CHANGE", "AUDIO_ALLOW_SAMPLES_CHANGE",
                                 "AUDIO_ALLOW_ANY_CHANGE"]}),
    ("AudioStatus", "i32", False, ("enum", "SDL_AudioStatus"), "SDL_AUDIO_",
     "Whether an audio device is playing.", {}),
    ("PowerState", "i32", False, ("enum", "SDL_PowerState"), "SDL_POWERSTATE_",
     "Whether the machine runs on a battery, and whether it charges.", {}),
    ("MessageBoxKind", "u32", False, ("enum", "SDL_MessageBoxFlags"), "SDL_MESSAGEBOX_",
     "The icon `show_message_box` gives its box.",
     {"only": ["SDL_MESSAGEBOX_ERROR", "SDL_MESSAGEBOX_WARNING",
               "SDL_MESSAGEBOX_INFORMATION"]}),
]


# The C enums SDL's functions take, which get a conversion from the binding's.
TO_C = {"SDL_GLattr", "SDL_FlashOperation", "SDL_Scancode", "SDL_BlendMode", "SDL_ScaleMode",
        "SDL_GameControllerButton", "SDL_GameControllerAxis", "SDL_SensorType",
        "SDL_SystemCursor", "SDL_GameControllerType"}


def members(text, where):
    kind, name = where
    if kind == "enum":
        # Comments may span lines and hold braces and words that look like members: drop
        # all but the `/**< … */` that documents the member before it. Then the braces of
        # this enum alone, whose body holds no brace of its own.
        plain = re.sub(r"/\*(?!\*<)(.|\n)*?\*/", "", text)
        m = re.search(r"typedef enum\s*\w*\s*\{([^{}]*)\}\s*" + re.escape(name) + r"\s*;", plain)
        if not m:
            sys.exit(f"no enum {name}")
        # A member's doc may go on over lines: one line of it.
        body = re.sub(r"/\*\*<(.*?)\*/", lambda d: "/**< " + " ".join(d.group(1).split()) + " */",
                      m.group(1), flags=re.S)
        out = []
        depth = 0
        for line in body.splitlines():
            # A line that starts inside a macro's brackets, `SDL_DEFINE_PIXELFORMAT(…`, goes on
            # with its arguments and names no member.
            inside = depth > 0
            code = re.sub(r"/\*.*?\*/|'.'", "", line)
            depth += code.count("(") - code.count(")")
            mm = re.match(r"\s*([A-Za-z_]\w*)\s*(=|,|$|/)", line)
            if not inside and mm and not line.strip().startswith(("/*", "*")) and "_" in mm.group(1):
                doc = re.search(r"/\*\*<\s*(.*?)\s*(\*/|$)", line)
                out.append((mm.group(1), doc.group(1) if doc else ""))
        return out
    out = []
    for line in text.splitlines():
        mm = re.match(r"#define\s+(" + re.escape(name) + r"\w*)\s+\S", line)
        if mm:
            doc = re.search(r"/\*\*<\s*(.*?)\s*(\*/|$)", line)
            out.append((mm.group(1), doc.group(1) if doc else ""))
    return out


def values(inc, names):
    src = '#define SDL_MAIN_HANDLED\n#include "SDL.h"\n#include <stdio.h>\nint main(void){\n'
    for n in names:
        src += f'  printf("%lld\\n", (long long)({n}));\n'
    src += "  return 0;\n}\n"
    with tempfile.TemporaryDirectory() as d:
        c = os.path.join(d, "v.c")
        exe = os.path.join(d, "v")
        open(c, "w").write(src)
        subprocess.run(["cc", "-I", inc, c, "-o", exe], check=True)
        out = subprocess.run([exe], check=True, capture_output=True, text=True).stdout
    return [int(x) for x in out.split()]


def variant(c_name, prefix, opts):
    v = c_name[len(prefix):] if c_name.startswith(prefix) else c_name
    if opts.get("strip_suffix") and v.endswith(opts["strip_suffix"]):
        v = v[: -len(opts["strip_suffix"])]
    v = opts.get("rename", {}).get(v, v)
    if opts.get("case") == "upper":
        v = v.upper()
    if v[0].isdigit():
        v = opts.get("digits", "_") + v
    return v


def main():
    inc = sys.argv[1]
    text = ""
    for f in sorted(os.listdir(inc)):
        if f.endswith(".h"):
            text += open(os.path.join(inc, f), encoding="utf-8", errors="replace").read()
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    enums = ['// SDL\'s enums, as SDL 2.32\'s headers declare them, written from them by',
             '// `tools/gen_enums.py`: each is the binding\'s own, so it has `name`, `from_value`',
             '// and `variants`, and a parameter that takes one takes `.SPACE` (Dazzle\'s D-0175).',
             '// `enums_test.dz` holds every value to SDL\'s.', '']
    tests = ["// Every variant of `enums.dz` is the value SDL's header gives it.", ""]
    for name, backing, flags, where, prefix, doc, opts in ENUMS:
        ms = members(text, where)
        if "only" in opts:
            ms = [m for m in ms if m[0] in opts["only"]]
            ms.sort(key=lambda m: opts["only"].index(m[0]))
        ms = [m for m in ms if m[0] not in opts.get("skip", [])]
        vals = values(inc, [m[0] for m in ms])
        if not flags:
            # A value two C names share is one variant, the first.
            seen = set()
            kept = []
            for (c, d), v in zip(ms, vals):
                if v not in seen:
                    seen.add(v)
                    kept.append(((c, d), v))
        else:
            kept = list(zip(ms, vals))
        for line in textwrap.wrap(doc, 92):
            enums.append(f"/// {line}")
        if flags:
            enums.append("#[flags]")
        enums.append(f"pub enum {name} : {backing} {{")
        tests.append("#[test]")
        snake = re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()
        tests.append(f"fn {snake}_is_sdl_s() {{")
        for (c, d), v in kept:
            if d:
                for line in textwrap.wrap(d.rstrip('.').strip(), 88):
                    enums.append(f"    /// {line}")
            lit = hex(v) if flags else str(v)
            enums.append(f"    {variant(c, prefix, opts)} = {lit}")
            tests.append(f"    assert({name}::{variant(c, prefix, opts)} as i64 == native::{c} as i64)")
        enums.append("}")
        enums.append("")
        # SDL's own enum, for a function that takes one: `as` makes no C enum from a number,
        # so each variant is matched to its C name.
        if where[0] == "enum" and where[1] in TO_C:
            enums.append(f"/// SDL's `{where[1]}` for a `{name}`.")
            enums.append(f"pub(module) fn {snake}_to_c(v: {name}) -> native::{where[1]} {{")
            enums.append("    switch v {")
            for (c, d), _ in kept:
                # As `dz fmt` lays it out.
                enums.append(f"        case {variant(c, prefix, opts)} {{")
                enums.append(f"            return .{c}")
                enums.append("        }")
            enums.append("    }")
            enums.append("}")
            enums.append("")
        tests.append("}")
        tests.append("")
    # A key's code is any character a layout types, `é` too, not only those SDL names, so
    # it is a struct with SDL's names as its constants, not an enum, which could not hold
    # the rest.
    ms = members(text, ("enum", "SDL_KeyCode"))
    vals = values(inc, [m[0] for m in ms])
    enums += [
        "/// What a key types in the user's layout: on a French keyboard the key `Scancode::Q` is",
        "/// `Keycode::A`. A letter or other character is its code point, lower case, so a code",
        "/// may be one SDL has no name for; `.ESCAPE` and the rest are SDL's names.",
        "pub struct Keycode {",
        "    pub value: i32",
        "",
    ]
    tests += ["#[test]", "fn keycode_is_sdl_s() {"]
    for (c, d), v in zip(ms, vals):
        name = variant(c, "SDLK_", {"case": "upper", "digits": "DIGIT_"})
        enums.append(f"    pub const {name}: Keycode = Keycode{{ value: {v} }}")
        tests.append(f"    assert(Keycode::{name}.value as i64 == native::{c} as i64)")
    enums += ["}", "",
              "impl Eq for Keycode {",
              "    fn eq(&self, rhs: &Keycode) -> bool {",
              "        return value == rhs.value",
              "    }",
              "}", "",
              "impl Hash for Keycode {",
              "    fn hash(&self) -> u64 {",
              "        return value.hash()",
              "    }",
              "}", ""]
    tests += ["}", ""]
    open(os.path.join(root, "src", "enums.dz"), "w").write("\n".join(enums))
    open(os.path.join(root, "src", "enums_test.dz"), "w").write("\n".join(tests))


main()
