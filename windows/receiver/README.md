# NikioCam — odbiornik Windows

[nikio.pl](https://nikio.pl) • [TikTok @nikio1337](https://www.tiktok.com/@nikio1337) • [YouTube @nikiogaming](https://www.youtube.com/@nikiogaming)

Current EXE: `dist/NikioCam/NikioCam.exe`. Historical protocol notes below.

Receiver/host desktop para Windows/Linux.

## Vídeo

A janela local continua sendo apenas preview/controle. A V0.6.1 também publica cada frame decodificado em shared memory (`CamDroidVideoV1`) para o plugin nativo do OBS.

**Nenhuma lógica de rotação do Android foi alterada.** A orientação do vídeo enviada ao OBS vem das dimensões do frame RTSP já decodificado.

No OBS não use mais **Captura de janela** quando estiver testando a source nativa `NikioCam`. Isso elimina área preta da janela e o efeito de recursão do próprio OBS.

### Probe de vídeo

Antes de testar o plugin, você pode validar o bridge:

```powershell
.\run_video_probe.bat
```

Abra o receiver em outro terminal, conecte ao celular e confira algo próximo de 30/60 FPS, resolução correta e `torn 0 / inválidos 0`.

## Áudio

- **Enviar OBS**: PCM 48 kHz estéreo s16 em `127.0.0.1:44560`.
- **Monitor PC**: OFF por padrão para evitar microfonia.

## Execução

Windows:

```powershell
.\run_receiver.bat
```

Linux:

```bash
./run_receiver.sh
```
