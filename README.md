<p align="center">
  <img src="assets/icon.png" alt="Logo PS4 Map" width="120">
</p>

<h1 align="center">PS4 Map para Windows</h1>

<p align="center">
  Mapeador open-source de controles <strong>PlayStation 4 (DualShock 4)</strong> e <strong>PlayStation 5 (DualSense / Edge)</strong> para Windows, feito em Python.<br>
  Suporta até <strong>4 controles simultâneos</strong>, botões nativos PlayStation (<strong>△ ○ × □</strong>) e <strong>Bridge Steam Link (XInput → DS4)</strong>.
</p>

<p align="center">
  <a href="https://github.com/Dr-Dorildo/PS4-Map-para-Windows/releases/latest"><strong>Baixar Instalador (.exe)</strong></a>
  · <a href="https://github.com/Dr-Dorildo/PS4-Map-para-Windows/issues">Reportar problema</a>
  · <a href="LICENSE">Licença MIT</a>
</p>

---

## Download e Instalação

1. Acesse a aba **[Releases](https://github.com/Dr-Dorildo/PS4-Map-para-Windows/releases/latest)** e baixe o **`PS4Map_Setup_v1.0.1.exe`**.
2. Execute o instalador e siga as instruções na tela (ele verifica automaticamente se você tem o driver **ViGEmBus** e oferece baixar o instalador oficial caso falte).
3. Abra o **PS4 Map** pelo Menu Iniciar ou Área de Trabalho — ao fechar no **X**, ele continua rodando na bandeja do sistema (perto do relógio).

> **Dica:** feche o DS4Windows antes de usar o PS4 Map para os dois programas não disputarem o mesmo controle.

## Recursos

- **Até 4 controles simultâneos** (USB ou Bluetooth) com reconexão automática.
- **Saída virtual configurável por slot** via ViGEmBus:
  - **DS4:** jogos compatíveis exibem botões nativos PlayStation (**△ ○ × □**).
  - **Xbox 360 (XInput):** compatibilidade universal.
- **Bridge Steam Link (`XInput → DS4 virtual`):** converte controles XInput recebidos via streaming de volta para DualShock 4 virtual no PC host.
- **Cor do LED (barra de luz) RGB** configurável por controle.
- **Bateria em tempo real** no Bluetooth e USB.
- **Touchpad configurável** (*Passthrough nativo*, *Clique = Select/Share* ou *Desativado*).
- **Deadzone radial** ajustável para analógicos e gatilhos.
- **Auto Profiles por jogo (`.exe`)** com troca automática entre `DS4` e `Xbox 360` (salvos em `%APPDATA%\PS4Map\profiles.json`).
- **Interface dark High-DPI**, sem janela CMD, com visualizador ao vivo dos botões, analógicos, gatilhos e taxa de pacotes (`Hz`/`ms`).

## Rodando pelo código-fonte (Desenvolvedores)

Requer **Python 3.10+** e driver **[ViGEmBus](https://github.com/nefarius/ViGEmBus/releases)**.

```bash
pip install -r requirements.txt
python main.py
