# Video Files Lister

## Create the Windows EXE

Open PowerShell in the project folder and run:

```powershell
& ".\.venv-1\Scripts\python.exe" -m PyInstaller --clean --noconfirm FileLister.spec
```

The executable is created at `dist\FileLister.exe`. This command rebuilds the
EXE only; it does not delete or package the user database or `covers` folder.
Keep those files beside the EXE so the application continues using the existing
database and cover images.

## TMDB metadata for the packaged app

To fetch movie metadata from TMDB in the packaged Windows app, configure your
own TMDB API Read Access Token. Each user must obtain and configure their own
token; do not share or publish it.

For a one-time launch, open PowerShell in the folder containing `FileLister.exe`
and run:

```powershell
$env:TMDB_API_READ_ACCESS_TOKEN = "your-TMDB-Read-Access-Token"
.\FileLister.exe
```

To make the token available for future launches, add a user environment
variable named `TMDB_API_READ_ACCESS_TOKEN` in Windows:

1. Search Windows for **Edit environment variables for your account**.
2. Under **User variables**, choose **New**.
3. Enter `TMDB_API_READ_ACCESS_TOKEN` as the variable name and your token as
   the value.
4. Save the change, then restart FileLister.

The app reads the token when it starts and sends it to TMDB's official API.
It is not stored in the app's settings. For more details, see
[TMDB_API.md](./TMDB_API.md).

When metadata is fetched from TMDB, FileLister generates Cover 2 from the
attached video using the Contact Sheet feature's default 5-row by 3-column
grid, rather than using TMDB's second artwork image.
