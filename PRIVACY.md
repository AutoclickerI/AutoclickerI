# Profile card privacy policy

This personal project displays [lycoris1600’s public solved.ac statistics](https://solved.ac/u/lycoris1600) on [Jihoon Kim’s GitHub profile](https://github.com/AutoclickerI). It is independent of solved.ac.

The scheduled job requests only this account’s public profile through the [solved.ac API](https://backstage.solved.ac/developer/docs). It uses the handle, tier, rating, solved count, class and current streak to draw a card and calculate progress toward the next tier. It discards the rest of the response. It does not ask visitors to sign in, track visitors or request access to their accounts.

GitHub hosts the public card and its previous versions in the repository history. Copies may remain in forks or caches. The workflow stores app credentials in GitHub Actions secrets. The repository owner can stop updates by disabling the workflow and revoke the app in solved.ac Backstage.

For questions or removal requests, contact [the repository owner](https://github.com/AutoclickerI) through the [profile repository](https://github.com/AutoclickerI/AutoclickerI/issues). Never include credentials in an issue.
