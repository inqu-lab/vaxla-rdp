# Växla 2.0 för Ubuntu med Xfce

**Beta 1 för Ubuntu 24.04 LTS, X11 och LightDM.** Välj **Växla 2.0** vid Ubuntus inloggning. När du har loggat in öppnas ditt Xfce-skrivbord direkt. Den lokala xRDP-rutan och beroendet av FreeRDP är borta. På distans använder du fortfarande en vanlig RDP-klient och ditt Linuxkonto.

Växla startar ett eget, beständigt skrivbord. Det går inte att flytta in program som redan körs i vanlig Xfce eller i Växla 1.0.2. **Prova först med ofarligt innehåll.** Hela kedjan med LightDM, en riktig fjärrinloggning och fysiska bildskärmar behöver testas på din dator.

## Förbered datorn

- Installera på datorn som du vill fjärrstyra. Använd ett personligt konto med lösenord. Stäng av automatisk och lösenordsfri lokal inloggning. Annars kan datorn visa skrivbordet igen när fjärrklienten tar över.
- Begränsa inkommande RDP till ett betrott nät eller VPN **före installation**. Ubuntu kan starta xRDP automatiskt på TCP 3389 när paketet installeras. Exponera inte tjänsten mot internet. Växla ändrar varken brandvägg, PAM eller xRDP:s globala inställningar.
- Spara ditt arbete. Logga ut från eventuella gamla xRDP-skrivbord via Xfces meny. Att stänga RDP-fönstret räcker inte. Installera från en vanlig lokal Xfce-session på samma konto. Andra användare med Växla 1 behöver också byta startfil eftersom paketet uppgraderas för hela datorn.
- Kontrollera att du kan välja en vanlig Xfce-session i LightDM om du vill gå tillbaka.

## Installation och uppgradering

Kör kommandona i mappen med det nedladdade paketet. Om du bygger själv finns instruktioner längst ned. Ubuntu hämtar beroenden från sina paketkällor. Paketen för xRDP och TigerVNC behöver Ubuntu Universe.

```sh
sudo apt install --no-install-recommends ./vaxla-rdp_2.0.0~beta1_all.deb
```

**Endast vid byte från 1.0.2** kör du följande kommando en gång efter paketbytet. Det tar bort den gamla omodifierade Växla-mallen i `~/startwm.sh`. Egna filer och symboliska länkar lämnas kvar. Om du har en egen startfil behöver du granska och säkerhetskopiera den innan du väljer att ersätta den.

```sh
vaxla-rdp avaktivera
```

**För alla installationer** kontrollerar du först om kontot redan har `Linger=yes`. Om svaret är nej aktiverar du det med den andra raden för att behålla skrivbordet när sista inloggningen försvinner.

```sh
loginctl show-user "$USER" -p Linger
sudo loginctl enable-linger "$USER"
```

Inställningen gäller hela kontot. Användarens systemd-hanterare startar vid uppstart och kan hålla bakgrundstjänster igång efter utloggning. Växla startar själva skrivbordet först vid första anslutningen. Utan linger kan sista frånkopplingen avsluta program med osparat arbete.

```sh
vaxla-rdp aktivera
vaxla-rdp kontroll
```

Aktiveringen skapar `~/startwm.sh` för ditt konto och laddar om användarens systemd-konfiguration. Spara SHA-256-värdet som visas för xRDP-certifikatet. Meddelandet om att Växla saknar aktivt skrivbord är normalt före första inloggningen.

## Använd Växla

1. **Lokalt.** Logga ut från vanliga Xfce. Välj **Växla 2.0** i LightDM och logga in som vanligt. Du ska komma direkt till skrivbordet. Ett separat skärmlås inne i Xfce kan fortfarande be om upplåsning efter inaktivitet.
2. **På distans.** Anslut med exempelvis Windows Fjärrskrivbord eller Remmina. Använd TLS och verifiera serverns certifikat. Välj **Xorg** om du får välja session och logga in som samma användare. Undvik automatisk återanslutning i klienten. När en ny visare tar över avslutas den gamla.
3. **Tillbaka vid datorn.** Logga in i **Växla 2.0** igen. Dina program ska finnas kvar och fjärrklienten ska tappa anslutningen.
4. **Lämna skrivbordet öppet.** Välj **Koppla från Växla** i Xfces programmeny eller kör `vaxla-rdp koppla-fran` i en terminal på skrivbordet. Du kan också stänga RDP-fönstret. I det fallet kan xRDP behålla en frånkopplad visare tills nästa övertagande.
5. **Avsluta skrivbordet.** Spara arbetet och välj **Logga ut** i Xfce. Då stängs programmen. Omstart, strömavbrott och stopp av användartjänsten avslutar också skrivbordet.

Kör inte vanlig Xfce parallellt med Växla på samma konto. Flera skärmar ska vara aktiverade som utökat skrivbord före anslutningen. Använd `mstsc /multimon` på Windows och kontrollera `allow_multimon=true` under `[Globals]` i xrdp.ini. Kontrollera resultatet med `xrandr --listmonitors` i Växla. Upplösning och skärmplacering beror på båda visarna. Skilda skalningsfaktorer, ljud, omdirigerade enheter och grafikprestanda är inte verifierade. Urklipp mellan visaren och det inre skrivbordet är avstängt.

## Kontrollera skärmskyddet

1. Öppna en textredigerare lokalt i Växla. Skriv en ofarlig provrad utan att spara. Kör `vaxla-rdp kontroll` och anteckna skrivbordets nummer.
2. Anslut på distans. Kontrollera samma fönster, provrad och skrivbordsnummer. Kontrollera att **alla** fysiska skärmar visar inloggningsskärmen eller är släckta och kräver inloggning.
3. Skriv en ny rad på distans. Den får inte visas på någon fysisk skärm. Kontrollera att den lokala musen och tangentbordet inte styr fjärrskrivbordet.
4. Logga in lokalt igen. Båda raderna ska finnas kvar. Verifiera att fjärrklienten kopplas bort. Testa också att koppla från, vänta en minut och logga in igen.

Avbryt privat arbete om något steg misslyckas. Växla kan inte mäta vad en fysisk bildskärm visar. Skyddet gäller mot insyn från en frånkopplad visare. Processer på samma Linuxkonto och administratörer är betrodda.

## Så fungerar det

```text
LightDM → lokal visare ──┐
                         ├─ vaxlad → Xtigervnc → Xfce och dina program
xRDP → Xorg → visare ────┘
```

- `vaxlad.service` är en systemd-tjänst för varje användare. Den körs utan root. Den hanterar en virtuell X11-skärm med egen Xauthority och en egen D-Bus för Xfce. Skrivbordets livstid är frikopplad från den lokala inloggningen och xRDP:s Xorg-session.
- Båda visarna använder TigerVNC i helskärm med en separat Xfwm4. VNC-trafiken går över en privat Unix-socket i `/run/user/<uid>/vaxla/` med katalogläge 0700. Ingen TCP-port för VNC eller det inre X11-skrivbordet öppnas. Växla tar aldrig emot ditt kontolösenord.
- Tjänsten kontrollerar anslutande användar-ID. Vid byte begär den att den tidigare visaren avslutas och väntar på att styranslutningen stängs. Om det tar för lång tid nekas övergången. TigerVNC är även inställt på att neka samtidig delning.
- Den lokala visaren är själva LightDM-sessionen. När den stängs ska LightDM återgå till inloggningen. På distans startar xrdp-sesman visaren via `~/startwm.sh` efter sin vanliga autentisering. xRDP:s Xorg-session kan avslutas utan att programmen i Växla avslutas.

## Felsökning

```sh
vaxla-rdp kontroll
systemctl --user status vaxlad.service
journalctl --user -u vaxlad.service -b -n 60
loginctl show-user "$USER" -p Linger
```

- **Visning** anger vilken visare som senast fick tillgång. `fjarr` kan betyda en kvarvarande xRDP-session utan aktiv nätverksanslutning. `ledig` betyder att ingen visare är ansluten.
- **Tillbaka vid inloggningen direkt.** Välj vanlig Xfce eller en textkonsol för felsökning. Kontrollera att användarens systemd och D-Bus körs, att `~/startwm.sh` är körbar och att Växla är aktiverat för rätt konto. Kör aldrig Växla med sudo.
- **Fel skrivbord på distans.** Logga ut ur eventuella äldre xRDP-sessioner efter att arbetet sparats. Kontrollera `EnableUserWindowManager=true` och `UserWindowManager=startwm.sh` under `[Globals]` i `/etc/xrdp/sesman.ini`. Använd profilen Xorg i `/etc/xrdp/xrdp.ini`.
- **Certifikatfel.** Kontrollera xRDP:s logg och att tjänstekontot xrdp kan läsa nyckeln, normalt via gruppen ssl-cert. Ge inte din vanliga användare åtkomst till privatnyckeln. Maskera användarnamn och adresser om du delar loggar.

## Avinstallation och återgång till 1.0.2

Spara allt och logga ut **inifrån Växlas Xfce**. Välj därefter vanlig Xfce vid lokal inloggning. Kontrollera att tjänsten har avslutats. Vid avinstallation lämnas xRDP och dess nätverkstjänst kvar.

```sh
vaxla-rdp avaktivera
sudo apt remove vaxla-rdp
systemctl --user daemon-reload
```

Om du själv aktiverade linger för Växla och inga andra tjänster behöver det kan du återställa med `sudo loginctl disable-linger "$USER"`. För att återgå till 1.0.2 installerar du därefter det gamla paketet med `sudo apt install ./vaxla-rdp_1.0.2_all.deb` och kör `vaxla-rdp aktivera` igen.

## Bygg och testa från källkod

Kör i 2.0-källkatalogen med Python 3 och dpkg-deb. Paketet hamnar i `dist/`.

```sh
python3 test.py
./build.sh
cd dist
```

Det separata grafiktestet kräver paketets körberoenden samt xvfb, xdotool, x11-xserver-utils och procps. Kör `python3 integration.py` i källkatalogen som vanlig användare i en testmiljö. Det startar en riktig Xfce-session med tillfällig hemkatalog och virtuella skärmar. Kör också `python3 integration.py --dual` för att växla mellan två virtuella skärmar på 960 × 720 och en på 1024 × 768 och tillbaka. Testet kontrollerar samma öppna fönster vid två byten, upplösning, inmatning, frånkoppling, X11-behörighet och att Xtigervnc saknar TCP-socklar.

Grafiktestet har körts på Debian 13 med TigerVNC 1.15 och med Ubuntu 24.04:s TigerVNC 1.13.1. Även flerskärmstestet gick igenom med 1.13.1. Testet startar tjänstens kod direkt. Det täcker inte systemd-inloggning, PAM, LightDM, RDP över nätet eller fysiska skärmar.
