# NikioCam — native OBS source

[nikio.pl](https://nikio.pl) • [TikTok @nikio1337](https://www.tiktok.com/@nikio1337) • [YouTube @nikiogaming](https://www.youtube.com/@nikiogaming)

Legacy OBS identifiers and DLL retained; protocol notes below.

Plugin nativo para OBS Studio. A mesma source **NikioCam** recebe:

- áudio PCM pelo bridge UDP local `127.0.0.1:44560`;
- vídeo I420 por shared memory local `CamDroidVideoV1`;
- timestamps derivados dos PTS do RTSP quando disponíveis.

O ID interno antigo da source (`wifi_cam_obs_audio`) foi preservado para que cenas criadas na V0.6.0B continuem reconhecendo a fonte.

## Importante sobre rotação

Esta fase **não altera nada no Android nem na lógica de rotação/câmera Samsung**. O plugin usa exatamente `width` e `height` do frame já decodificado pelo receiver. Se o stream muda de landscape para portrait, o próximo frame entregue ao OBS já leva as novas dimensões.

## Build Windows

Requisitos locais:

- Visual Studio 2022 ou Visual Studio 2026 com **Desktop development with C++**;
- Windows 10/11 SDK;
- CMake 3.28+;
- internet na primeira compilação.

```powershell
cd <caminho-do-repositorio>\obs-plugin
.\build_windows.ps1 -Clean
```

O binário continua se chamando `camdroid-audio.dll` nesta fase para não criar resíduos/duplicatas de plugin durante a migração. A source visível no OBS passa a se chamar apenas **NikioCam**.

Depois, com o OBS fechado:

```powershell
.\install_windows.ps1
```

## Teste

1. Feche `run_audio_probe.bat` e `run_video_probe.bat` antes de abrir a source no OBS.
2. Recompile e reinstale o plugin.
3. Abra o OBS.
4. Se você já tinha `CamDroid Audio` na cena, ela deve reaparecer como **NikioCam** e agora ter vídeo + áudio.
5. Se necessário, remova a antiga **Captura de janela** e adicione `+ -> NikioCam`.
6. Abra o NikioCam Host e conecte ao celular.

O resultado esperado é vídeo direto no canvas + áudio no Mixer, sem capturar a janela do receiver e sem efeito de espelho infinito.

## Diagnóstico

O log do OBS usa o prefixo `[NikioCam]` e mostra separadamente áudio e vídeo. O receiver também possui `run_video_probe.bat` para validar somente a shared memory antes do OBS.

## v0.6.75 — timestamp compatibility
The reserved 32-bit video slot field now identifies valid media timestamps (1) or local monotonic fallback (2). Legacy zero flags retain legacy interpretation; the 64-byte slot and all V1 identifiers are unchanged. New plugin preserves valid zero video PTS. Audio fallback continues the previous block end with rational remainder when packet sequence and arrival are continuous, otherwise anchors to OBS local time. Valid media PTS remains unchanged, even after reconnect. OBS logs fallback/anchors/media_resumes. This is not a common RTP epoch or a physical lip-sync guarantee. Rebuild and explicitly reinstall the DLL with OBS closed to use the new interpretation. The local CMake build runs the standalone clock test via CTest before publishing the DLL.

## v0.6.76 — continuity and idle polling
Audio flag 0x02 marks the first successfully submitted PCM datagram of a receiver epoch or audio re-enable; older V1 readers ignore the bit. Failed encoded send attempts consume sequence IDs; a lost epoch marker is possible on UDP. New readers log gap events, estimated missing IDs (only short forward gaps up to 4096), discontinuities and epoch markers. These are not proof of packet delivery or lost audio duration. A known discontinuity invalidates fallback continuity, valid media PTS is still passed through. Video polling stays at 1 ms while fresh, backs off to 10 ms after 100 ms and 50 ms after 1 s without new frames; recovery may wait up to the current sleep plus OS scheduling. Retained writer identity prevents replay of the same last slot on mapping reopen. Same-PID/sequence collisions without observed reset remain possible. New DLL must be rebuilt and installed explicitly.

## v0.6.93
Standalone recursive uninstall script retired, no automatic deletion. For updates or rollback use the current graphical builder with OBS and receiver closed. Existing legacy installations require explicit migration and backup. New candidate installer only supports optional fresh plugin installation; does not replace existing directories. Windows acceptance pending.
