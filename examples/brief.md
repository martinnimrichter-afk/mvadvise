# Task
A nightly job that copies a folder of about 40 GB from a file server to a backup disk, for a small office with one administrator.

# State
Verified: the copy takes 50 minutes on the first run. The backup disk has 100 GB free.
Assumption: users do not work at night, so no file is open while the job runs.

# Intent
Mirror the folder every night, including deletions, and send an e-mail when the job fails.

# Questions
1. What does this plan not protect against?
2. Which check would show that the backup can really be restored?
