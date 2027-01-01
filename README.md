# SDL 2 for Dazzle

[SDL](https://www.libsdl.org) 2.32 for [Dazzle](https://github.com/dazzle-lang/Dazzle):
windows, a 2D renderer, OpenGL contexts, the keyboard, mouse, touch and game controllers,
and sound, spelt as Dazzle spells it. `sdl::Window::create` calls the header's
`SDL_CreateWindow`, and each function's doc comment names the one it calls and its C
declaration.

```toml
[dependencies]
sdl = { git = "https://github.com/dazzle-lang/sdl2", version = "0.4.0" }
std = { open = true }
```

It needs Dazzle 0.7, which until its release is a `dz` built from Dazzle's `master`. On
Dazzle 0.6, use `version = "0.3.0"`; on 0.5, 0.2.1.

```dz
struct Game {
    pub window:   sdl::Window
    pub renderer: sdl::Renderer
}

impl Drop for Game {
    #[main_thread]
    fn drop(&mut self) {
        sdl::quit()
    }
}

on start() !-> Game {
    sdl::init(.{ .VIDEO }) or return
    let at = sdl::WINDOWPOS_CENTERED
    let window = sdl::Window::create("Dazzle + SDL", at, at, 640, 360, .{}) or return
    let renderer = sdl::Renderer::create(&window, .{ .PRESENTVSYNC }) or return
    return Game{ window: window, renderer: renderer }
}

on tick(game: &mut Game) -> Flow {
    loop {
        let e = sdl::poll_event() or break
        switch e {
            case QuitEvent {
                return .Stop
            }
            case KeyboardEvent(k) {
                if k.down && k.key == sdl::Keycode::ESCAPE {
                    return .Stop
                }
            }
            default {}
        }
    }
    let renderer = &game.renderer
    renderer.set_draw_color(sdl::Color{ r: 30, g: 30, b: 40 })
    renderer.clear()
    renderer.set_draw_color(sdl::Color{ r: 220, g: 80, b: 60 })
    renderer.fill_rect(sdl::FRect{ x: 300, y: 160, w: 40, h: 40 })
    renderer.present()
    return .Continue
}
```

[`examples/hello`](examples/hello) is that and a little more: a texture made from a
surface, the arrow keys and the mouse.

`dz build` fetches this module and SDL itself, at the commits your project's `dazzle.lock`
pins, and builds SDL with its own CMake from the recipe in [`dazzle.toml`](dazzle.toml), as
a static library, for Windows, Linux and macOS. On Linux SDL finds what the system has:
install the X11 development packages (`libx11-dev`, `libxext-dev`, and Xrandr, Xcursor, Xi
and Xinerama's for all of SDL's window features), and ALSA's or PulseAudio's (`libasound2-dev`,
`libpulse-dev`) for sound. `SDL_MAIN_HANDLED` is defined, so a program's `main` is its own:
`sdl::init` tells SDL so.

## What is reviewed

`dz bind` wrote the first draft from `SDL.h` (Dazzle's spec §15.2). Every function has been
reviewed since, against SDL 2.32's source, and is safe to call. Nothing is left under
`#[review]`, and `dz bind` run again over the binding adds nothing.

- **A handle is a type of this module, which frees it in `drop`**: `Window`, `Renderer`,
  `Texture`, `GlContext`, `Surface`, `Cursor`, `Controller`, `Joystick`, `AudioDevice`, `Wav`
  and `AudioStream`. What SDL destroys with something else is kept alive by it: a `Texture`
  keeps its renderer, and a `Renderer` and a `GlContext` keep their window, so they may be
  dropped in any order. `sdl::quit` and `sdl::quit_sub_system` destroy every window and
  device SDL has. A handle made before may be dropped after, which does nothing; any other use
  of it stops the program with a message that says so, also once SDL is started again. A
  `Surface`, a `Wav` and an `AudioStream` are the program's memory, and work on. Neither may
  be called while a texture is locked.
- **What can fail returns an error, and SDL's message with it**:
  `sdl::Window::create(…) or panic!("{}", sdl::get_error())`, `sdl::init(…)`,
  `texture.update(…)`. What draws returns nothing: SDL fails it only for a renderer or
  texture that is not one, which the binding's types always are, so a frame's hundred draws
  are not a hundred `or`s. A texture of another renderer is a panic.
- **The renderer draws in floats**, as SDL 3 does: `draw_line`, `fill_rect` and `copy` call
  SDL's `F` forms, and the integer ones are not bound. `copy_ex` flips both ways at once,
  `.{ .HORIZONTAL, .VERTICAL }`.
- **Events are one union**, `sdl::Event`, of structs of this module: `QuitEvent`,
  `WindowEvent`, `KeyboardEvent`, `MouseButtonEvent`, `ControllerAxisEvent`, `DropEvent`
  and the rest, with SDL's text copied into a `String`. An event the binding has no struct
  for is an `OtherEvent` with SDL's number for it.
- **SDL's enums are the binding's own**, written from the headers by
  [`tools/gen_enums.py`](tools/gen_enums.py) into [`src/enums.dz`](src/enums.dz) and held to
  SDL's values by `dz test`: `sdl::Scancode`, `sdl::PixelFormat`, `sdl::ControllerButton`,
  with `name()`, `from_value` and `variants()`. Sets of bits are `#[flags]` enums,
  `.{ .VIDEO, .AUDIO }` and `buttons.has(.LEFT)`. A key's `Keycode` is a struct, since SDL
  gives any Unicode character one: `sdl::Keycode::ESCAPE`, `key.name()`.
  `sdl::PIXELFORMAT_RGBA32` and the other byte-order formats are constants.
- **A point is `std`'s vector**: `SDL_FPoint` is a `Vec2` and `SDL_Point` a `Vec2i`, so a
  program has one vector type beside ImGui's binding and any other. A rectangle, which
  `std` has no type for, is the binding's own, `sdl::Rect` and `sdl::FRect`, with
  `contains`, `intersect` and `united`. Points, rectangles and `Vertex` are laid out as
  SDL's, so a slice of them goes to SDL as it is: `renderer.draw_lines(&points)` copies
  nothing.
- **A pointer and a count are a slice**, and what SDL returns in a list it allocated is a
  `List`, copied and freed: `sdl::get_preferred_locales()`.
  Text SDL returns is a `String`, or `const &str` where SDL keeps it for the program's life,
  `sdl::get_platform()`. A surface's pixels are `surface.pixels()`, and a streaming
  texture's are `texture.lock(…)`'s, until it goes out of scope.
- **Sound is queued**, as SDL 3's is: `AudioDevice::open(none, false, spec)` and
  `device.queue(samples)` from the program's own thread. SDL's callback, which runs on a
  thread of SDL's, is not bound. `Wav::load` loads a WAV file and `AudioStream` converts
  samples.
- **A library over SDL's own C reaches SDL's own pointers**, as Dear ImGui's SDL2 backend
  does: `window.native()` and `gl.native()`, each good while its handle is,
  `window.share()` to keep a window open as long as the library keeps its pointer, and
  `sdl::poll_raw_event()`, whose `RawEvent` is SDL's `SDL_Event` beside `event()`, the
  binding's.
- **A count is a `usize`, and an index SDL may not have is an optional**:
  `controller.player_index()` is `i32?`, `sdl::get_num_audio_devices(false)` is `none` where
  the system cannot list them.

**What is not bound** says so beside what is, in a `// Not bound:` comment naming each C
function and why, and [`src/not_bound.dz`](src/not_bound.dz) lists the headers left out
whole: SDL's copy of the C library, its threads, mutexes, atomics and logging, which
Dazzle's `std` has; its streams (`SDL_RWops`), which the binding opens and closes inside
`load_bmp` and `Wav::load`; force feedback (`SDL_haptic.h`), a phone's sensors, raw HID
devices, shaped windows, Metal views, and SDL 1's audio functions. A window's surface is not
bound either: a program draws with the renderer or OpenGL.

## What 0.4.0 changed

It is 0.3.0 for Dazzle 0.7, where a program starts at `on start` and its frames are `on tick`:
the example and the program above are written so. The binding itself is unchanged.

## What 0.3.0 changed

- **A handle used after SDL is stopped panics.** `quit` and `quit_sub_system` free what SDL
  owns, and a texture, a window, a renderer, a joystick, a controller or an audio device used
  after them, or after SDL was started again, handed SDL what it had freed.
- **Pixels are checked by the row, and a lock by its rectangle**: `Texture::update`,
  `Texture::lock`, `Renderer::read_pixels` and `Surface::from_pixels` panic where SDL would
  have read or written past the slice or the texture.
- **A `RawEvent` is moved, not copied**, and frees SDL's text once, when it is dropped.
- **Names that were no value are gone**: `PixelFormat`'s `SDL_PACKEDLAYOUT_…`,
  `PowerLevel::MAX` and `ControllerType::MAX`.

## Working on it

`dz test` runs the tests, which need no screen, sound card or controller: rectangles,
surfaces, a software renderer on SDL's `dummy` video driver, sound converted and loaded
from memory, and every enum held to SDL's value.

[`misuse/`](misuse) holds what the binding is to stop: programs `dz check` must refuse, each
with the error it is refused with, and programs that must end with a panic that says why, or
end well.

```sh
python3 misuse/run.py path/to/dz
```

To change the enums, edit `tools/gen_enums.py` and run it with SDL's headers, which `dz build`
installs under `build/cmake/`:

```sh
python3 tools/gen_enums.py build/cmake/sdl2/Debug/install/include/SDL2
```

To bring in a newer SDL 2, change `rev` in `dazzle.toml` and run `dz bind` from a project
that depends on SDL's recipe, `--out` this repository: it keeps what is written, adds what
the header has that the binding does not, and marks for review each function the header
changed.

SDL is under the zlib licence; this binding is under the [MIT licence](LICENSE).
