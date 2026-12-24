<img src="assets/whatsnew.svg" width="96" alt="">

# whatsnew

A terminal app to find and download TV shows, movies and anime, without visiting torrent websites. It also shows
what is new, and tells you when a new episode or a movie you wait for is out.

| | TV shows | Movies | Anime |
| --- | --- | --- | --- |
| Search and download | yes | yes | yes |
| What is new, with posters, descriptions and ratings | yes | yes, with a [free key](#new-movies) | what TVmaze lists |
| Favourites: what is out, when the next one comes, and a notification | yes | yes, with a [free key](#new-movies) | what TVmaze lists |

- **Search** in one place: `c` switches between TV, movies, anime and everything
- **Downloads** in the background, with speed limits, seeding rules, a folder per show, and a warning when a torrent
  contains a program instead of a video
- **Settings** for folder, limits, preferred quality, countries, language and notifications

New shows come from [TVmaze](https://www.tvmaze.com/api) (no account needed), search goes through
[torlink](https://github.com/baairon/torlink), and [qBittorrent](https://www.qbittorrent.org) downloads in the
background. Only download what you have the right to.

## Dependencies

| Needed | For | Arch Linux |
| --- | --- | --- |
| [uv](https://docs.astral.sh/uv/) | installing the app; it also gets Python 3.12+ and the Python packages | `sudo pacman -S uv` |
| [torlink](https://github.com/baairon/torlink) (`torlnk`) | searching | `yay -S torlink` or `npm install -g torlnk` |
| `qbittorrent-nox` 5 or newer | downloading | `sudo pacman -S qbittorrent-nox` |

| Optional | For | Arch Linux |
| --- | --- | --- |
| A terminal that shows images, such as [kitty](https://sw.kovidgoyal.net/kitty/), Ghostty or foot | sharp posters; the app runs in any modern terminal, and others draw posters in coloured blocks | `sudo pacman -S kitty` |
| `notify-send` | desktop notifications | `sudo pacman -S libnotify` |
| `xdg-open` | playing a download in your video player | `sudo pacman -S xdg-utils` |
| systemd | checking for new episodes while the app is closed | already there |

The Python packages (Textual, textual-image, httpx, pydantic, platformdirs) are listed in `pyproject.toml` and
install by themselves. Made for Linux; other systems are untested.

## New movies

The list of new movies comes from [TMDB](https://www.themoviedb.org), which gives every user a key of their own; its
terms do not allow sharing one. Everything else in the app works without it.

1. Make a free account at [themoviedb.org](https://www.themoviedb.org/signup).
2. Ask for a key for personal use at [themoviedb.org/settings/api](https://www.themoviedb.org/settings/api).
3. Paste the API key or the read access token in Settings (`5`) and save with `ctrl+s`.
4. Press `c` on the first page. `u` shows what comes out in the next two months.

The key stays in `~/.config/whatsnew/settings.json`, which only you can read. The list holds movies that are out
digitally or on disc in the first country of your settings.

This product uses the TMDB API but is not endorsed or certified by TMDB.

## Install

```sh
git clone https://github.com/buzzdead/whatsnew
cd whatsnew
uv tool install --editable .
whatsnew
```

To have it in your app launcher, with its icon (made for kitty; change `Exec` for another terminal):

```sh
install -Dm644 assets/whatsnew.svg -t ~/.local/share/icons/hicolor/scalable/apps/
install -Dm644 assets/whatsnew.desktop -t ~/.local/share/applications/
```

If the launcher shows a "missing" symbol instead of the icon, restart your desktop shell once.

## Keys

| Tab | Keys |
| --- | --- |
| Everywhere | `←` `→` or `1`–`5` change page, `/` type a search, `esc` back, `ctrl+p` themes, `q` quit |
| New | `c` TV or movies, `enter` find torrents, `f` favourite, `s` sort, `n` new seasons too, `a` all types, `l` all languages, `r` refresh |
| Favourites | `enter` find the movie or the next episode, `n` add any show or movie, `m` mark as seen, `x` remove, `r` refresh |
| Search | `/` type, `enter` or `d` download, `s` sort, `c` TV, movies, anime or all |
| Downloads | `enter` play, `o` open the folder, `p` pause/resume, `x` remove from the list (files stay) |
| Settings | `↑` `↓` move, `enter` open a choice, `ctrl+s` save |

## How it decides

- **Favourites**: an episode counts as yours when its download is done, not when it starts. Remove the download before
  that and the episode is listed as missing again. A season pack ticks off every episode that was missing.
- **Movies you wait for**: "out" means digitally or on disc in the first country of your settings, not in cinemas. The
  date is looked up again each time, since many are only set late.
- **Notifications** follow the official dates; it can take a few hours more before there is something to download.
- **Folders**: `Show/Season 01/`, from the show you picked or else from the torrent's name. Movies go straight into the
  download folder.
- **Fakes**: a torrent with a program in it (`.exe`, `.lnk`, `.msi` and so on) is paused once, with a warning. Resume it
  with `p` if you know what it is. This is no virus scanner.

## In the background

qBittorrent starts at the first download, with a profile of its own: a qBittorrent you already use is not touched.
It only listens for commands on this computer, with a new password at every start. Quitting stops it, unless
something is still downloading or "Seed after quitting" is on.

"Check while closed" in the settings adds a systemd user timer that runs `whatsnew --check` four times a day. It
notifies you about new episodes and movies, and stops qBittorrent when it is still running with nothing left to do.

| What | Where |
| --- | --- |
| Settings | `~/.config/whatsnew/settings.json` |
| Favourites, qBittorrent profile | `~/.local/share/whatsnew/` |
| Log | `~/.local/state/whatsnew/qbittorrent.log` |

## Code

- `core/`: models, rules, and the interfaces (`ports.py`) the rest relies on
- `adapters/`: TVmaze, TMDB, torlink, qBittorrent, files. Another search or download program is a new file here, wired up
  in `app.py`
- `ui/`: one file per tab

```sh
uv run pytest && uv run ruff check . && uv run mypy src && uv run lint-imports
```

## License

[MIT](LICENSE)
