# PS4 Map para Windows

Mapeador open-source de controles **PlayStation 4 (DualShock 4)** e **PlayStation 5 (DualSense / Edge)** em **Python** para Windows, com suporte a até **4 controles simultâneos** e **Bridge Steam Link (`XInput → DS4`)**.

## Recursos
- **Até 4 controles simultâneos** (USB ou Bluetooth) com reconexão automática.
- **Botões PlayStation nativos (`△ ○ × □`)** via DualShock 4 virtual e fallback **Xbox 360 / XInput** via ViGEmBus.
- **Bridge Steam Link (`XInput → DS4 virtual`)** para recuperar ícones PlayStation no PC host durante streaming.
- **LED RGB por controle**, **bateria Bluetooth em tempo real**, **touchpad configurável** e **deadzone radial**.
- **Auto Profiles por jogo (`.exe`)** salvos em `%APPDATA%\PS4Map\profiles.json` na versão instalada.
- **Interface dark High-DPI**, sem janela CMD e **bandeja do sistema** (roda em segundo plano como Steam/WhatsApp).

## Fase 3 — Gerar `.exe` e Instalador do Windows
Dê duplo clique em **`GERAR_INSTALADOR.bat`**:
1. Instala `PyInstaller` e as dependências automaticamente.
2. Compila `dist\PS4 Map\PS4 Map.exe` com a logo transparente (`assets\icon.ico`) e sem janela CMD.
3. Compila o instalador único `installer\output\PS4Map_Setup_v1.0.0.exe` via **Inno Setup 6** (instala em `Program Files`, cria atalhos e oferece iniciar minimizado com o Windows).
