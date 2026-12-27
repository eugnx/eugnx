# Install your GitHub Mixtape

1. Sign in to GitHub. Create a **public** repository whose name is exactly your GitHub username (for example, if you are `example-user`, create `example-user/example-user`). If you already have this profile repository, back up your existing README before replacing it.
2. Extract this ZIP. Copy the contents of the `GitHub-Mixtape` folder into your profile repository so the file paths below are at its root. Make sure the hidden `.github` folder is included.

       README.md
       config.json
       assets/mixtape.svg
       scripts/generate_mixtape.py
       .github/workflows/mixtape.yml
       SETUP.md

   You can use Git from your computer (recommended for keeping the hidden workflow folder):

   ```bash
   git clone https://github.com/YOUR_USERNAME/YOUR_USERNAME.git
   cd YOUR_USERNAME
   # Copy the extracted folder's contents here, including .github
   git add .
   git commit -m "Add GitHub profile mixtape"
   git push
   ```

   Replace YOUR_USERNAME with your actual handle. If the repository is new and empty, GitHub may warn that you cloned an empty repository; this is normal.
3. Edit `config.json` if you want to change the title or display name. The workflow discovers the repository owner's username automatically, so you don't need to hardcode your handle. Set `featured_repositories` to an ordered array of exact repository names to put those tracks first; the rest are filled by recent push activity. Archived repositories, forks, and the profile README repository itself are excluded from the tracklist.
4. Commit to your default branch. Go to **Actions → Refresh GitHub Mixtape → Run workflow** and select that branch. If Actions is disabled, enable it for this repository. The workflow requests read/write repository contents permission so its automation can commit the updated graphics.
5. On success, the placeholder is replaced by your own data. Refresh your GitHub profile. Future runs are scheduled every six hours (UTC); actual execution and profile image caching can cause a delay.

## If contribution bars are unavailable

The standard Actions token is tried automatically. If GitHub does not expose your contribution calendar to that token, the other stats still appear, and the SVG says that contribution data is unavailable.

If that happens, create a separate GitHub personal access token with the minimal access necessary to read your profile contribution calendar (a classic token with `read:user` is an option). Do not grant the broad `repo` scope just for this project. In your profile repository, go to **Settings → Secrets and variables → Actions → New repository secret**, name it `MIXTAPE_TOKEN`, paste the token as the secret value, then rerun the workflow. Never put the token in README.md, config.json, a commit, or an issue. The secret is used only for API requests; the built-in Actions token is used for git pushes. If repository settings or branch protection prevent pushes, adjust the workflow/repository policy appropriately rather than granting unnecessary token permissions.

## Include private repository statistics

The profile artwork can show the total repository count, private repository count and combined stars. Only the aggregate count, aggregate star count and UTC date are stored in `assets/private-stats.json`. No private repository names, URLs, languages, source code, or individual stars are published; public projects alone appear in the tracklist and language mix.

1. Go to [GitHub fine-grained personal access tokens](https://github.com/settings/personal-access-tokens/new).
2. Name the token `Mixtape private metadata`, choose an expiration, and choose your own account as the resource owner.
3. For repository access, choose **All repositories** to keep the total accurate as you create private repos. Alternatively selecting repositories limits the displayed count to those accessible to the token.
4. Under repository permissions, keep only the required **Metadata: Read-only** permission. Leave all other permissions unset; neither source code access nor write access is needed.
5. Generate the token, then save it directly as a repository Actions secret named `MIXTAPE_PRIVATE_TOKEN` under **Settings → Secrets and variables → Actions**. Never share the token in chat or commit it to the repository.
6. Rerun **Refresh GitHub Mixtape**. The private aggregate will refresh alongside the public stats using the read-only token. If the token expires or fails, the last verified snapshot is retained and labelled with its date; replace the secret to resume automatic refresh.

Enable **Private contributions** from your GitHub profile's contribution settings if you also want GitHub to display anonymized private contribution activity. The equalizer reflects the contribution calendar available to its existing token, not private repository names.

## What updates

- Public repository count and followers from GitHub's REST API.
- Aggregate private repository count and stars from authorized read-only metadata access (or a dated snapshot).
- Combined stars across the owner's public and accessible private repositories, including forks.
- Tracklist: up to five recent or configured featured non-fork, non-archived repositories, with language and current stars.
- Main language: most common primary language among public non-fork repositories.
- Equalizer: contribution counts across the last 52 GitHub calendar weeks, including the current partial week. Each column's height is proportional to the weekly total. The displayed total is the sum of those columns, not necessarily every contribution in the full rolling calendar year.
- Only files whose content changed are committed. The art is SVG, not an interactive audio player; the project credits below it are real clickable repository links.

GitHub Actions schedules can run late and may be disabled in inactive public repositories. Open Actions and rerun manually if needed.

## Customize

The colors and layout are in `scripts/generate_mixtape.py`. Change the README's liner notes freely, but keep both MIXTAPE markers intact so the workflow can replace the track credits.

Use `python3 scripts/generate_mixtape.py --preview preview.svg` locally to create a clearly labelled preview with sample data without touching your live README. To test with live data locally, set `GH_TOKEN` and `GITHUB_USERNAME` in your environment, then run `python3 scripts/generate_mixtape.py`.

No external packages are required. GitHub serves the SVG directly from your own profile repository.
