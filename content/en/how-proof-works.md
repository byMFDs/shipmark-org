# How proof works

A project can earn three hallmarks. Each is a fact we check ourselves and check again, never something the author types in.

Hallmarks are worked out from the latest checks every time a page is shown, so a mark that no longer holds simply disappears. None of them says who wrote the code.

## Repo owner {#authored}

**What it means:** the public GitHub repository linked to the project belongs to the personal GitHub account of the person who posted it, or holds this project's verification file, which only someone with write access can add. It is about the repository, not about who wrote the code.

**How to earn it:**

1. On the project's edit page, enter the repository as `owner/name` and save.
2. Press "Check repository". We ask GitHub's public API about it.
3. If the repository belongs to your personal GitHub account and is not a fork, the mark appears.
4. Organisation or team repository: copy the project's token from "Organisation or team repository?", add a file named `.shipmark-verify` with only that token to the root of the default branch, then press "Check repository" again.

Accounts and repositories are compared by GitHub's numeric ids, not by names: renaming changes nothing, and a deleted repository recreated under the same name is a different repository. We only read public data.

**What else we record:** when the repository was created, its first commit, how many commits come from your account and when the first and latest were made, and in how many weeks your commits changed code (bots do not count). The project page lists these facts under "What was checked". Commit dates are written by whoever makes the commit, so they describe the history; they do not prove it.

**How it is checked again:** every week we look the repository up again by its id.

## Domain verified {#live}

**What it means:** the author controls the domain the project runs on.

**How to earn it:**

1. Add the live URL on the project's edit page and save. The page then shows a token made for this project and this domain.
2. Choose one way to show the token:
   - a DNS TXT record on the domain (works for any site), or
   - a meta tag inside `<head>` of the homepage, which must load publicly (no login), answer 200 OK within 5 seconds and stay under 512 KB.
3. Press "Verify now". DNS changes can take from a few minutes up to an hour to appear.
4. Keep the record or the tag afterwards: it is checked again.

`www.example.com` and `example.com` count as the same domain. The bare address of a hosting service shared by many sites (such as `github.io` or `vercel.app`) cannot be verified; your own address on it (`yourname.github.io`) can.

**How it is checked again:** once a day we re-check every domain that has not been confirmed in the last 30 days. The mark holds only while the domain was confirmed in the last 35 days.

## Steady {#steady}

**What it means:** the project stays up, not just on launch day.

**How to earn it:** there is nothing to do. While a project has Domain verified, we request its live URL about every 3 hours. A check succeeds when the site answers with an HTTP status below 400 within 5 seconds, from the verified domain (an answer only after a redirect to another domain fails). The mark is earned when, over the last 30 days:

- there were at least 40 checks, and
- at least 95% of them succeeded.

The project page shows the uptime percentage and a 30-day strip. Results are kept for 90 days.

## When a check fails {#when-checks-fail}

A mark comes off as soon as its fact stops being true, and it comes back when the check passes again. Every time Repo owner or Domain verified is earned or removed, the change is recorded in our internal log.

- **Repo owner** is removed when the repository is deleted, made private or transferred to another account, becomes a fork, the verification file is gone, or the author links a different repository. When GitHub does not answer, nothing changes and the next run tries again.
- **Domain verified** is removed at once when the token is gone from DNS or from the homepage. When the site or its DNS does not answer, we try again on the next run; after 35 days without a confirmation the mark is gone. Changing the live URL to another domain starts over.
- **Steady** is removed when uptime over the last 30 days falls below 95% or the project loses Domain verified. A short outage does not take it away.

A failed manual "Verify now" never removes a mark: you may simply be trying the other method.

## How we prevent gaming {#anti-gaming}

- A domain can be verified for only one project at a time, and a repository can be linked to only one project.
- Tokens are random, made for one project and one domain, and never reused.
- Forks never count, on either path to Repo owner.
- Repo owner waits for a short manual review in three cases: the first commit is much older than the repository, the same first commit belongs to a repository linked to another project here, or GitHub shows no commits from your account.
- Checks are limited: up to 5 domain checks per 10 minutes, and the same repository once every 10 minutes.
- Anyone can report a project they think is copied or misleading. Moderators review reports and can hide projects.

## What is self-declared {#self-declared}

These parts of a project are written by the author and **not** checked by us. The page labels them "self-declared":

- "Built with": the AI tools the author says they used;
- the build time and the story of how it was built;
- name, tagline, description, screenshots, tags and the launch date.

## What we cannot check {#limits}

{{ site_name }} checks facts it can prove: who owns the linked GitHub repository, who controls the domain, and whether the site answers. It does not and cannot check who wrote the code, how much AI was used, or the quality or safety of a product. Commit history and dates can be changed by the repository owner. If you think a project is copied, report it.

## Badges next to a name {#badges}

Badges describe a person's role on {{ site_name }}, not their projects. They are given by the site's administrators and say when they were given.

- **Official account:** run by the {{ site_name }} team, for example the account that posts news. It has no special rights on the site.
- **Moderator:** a person who helps moderate {{ site_name }}. Moderators review reports and can remove content or limit accounts within fixed limits, always with a reason the person sees.

Tap or click a badge to see what it means and since when the person has it. Badges cannot be bought or requested.
