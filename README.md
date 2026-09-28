# Misc Python Scripts
A collection of miscellaneous to automate tasks

- Minecraft Mod Sort is a script I use to automatically separate Minecraft server-side mods from client-side mods for my modded Minecraft servers. Some mods have to be manually inputted.

**Example Command:** python sort_minecraft_mods.py "path/to/minecraft/mods/folder"

- Playlist Copy is a script I use to take an m3u playlist from music bee and copy it over sequentially to my snowsky echo mini. m3u file is placed in the same directory as the script.

**Example Command:** python m3u_copy.py "My Playlist.m3u" "[snowsky directory]" --music-root "C:\MusicBee\Music\My Playlist"

- Minecraft Server Backup is the script I use to backup my Minecraft Java/Bedrock and Hytale servers. Made to use alongside docker and requires a config.yaml that looks like this:
```
external_drive_path: "B:/"
keep_backups: 10

servers:
  - name: "example_server"
    prefix: "ES"
    type: "java"
    server_src_path: "./servers/example_server"
    world_path: "./servers/swordsedge/worlds/world"
    start_command: "docker compose up -d example_server"
    rcon_host: "127.0.0.1"
    rcon_port: 420
    rcon_password: "password"
    stop_wait_seconds: 60
    rcon_timeout: 10
```
