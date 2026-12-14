# Deploy Workwell from GitHub to AWS

This path uses GitHub Actions to test both containers and AWS Elastic Beanstalk to build them on one EC2 instance. You only need Git push access, a browser and an AWS account with permission to create the environment. Docker, the AWS CLI and AWS keys on your laptop are unnecessary.

**Use the synthetic demo data only.** This app has no sign-in. A single-instance web environment can accept public HTTP traffic by default. Keep the demo restricted to trusted users, leave the optional provider key unset, and add HTTPS and access controls before using sensitive information.

## AWS Free plan setup

1. If you are new to AWS, open [Sign up for AWS](https://signin.aws.amazon.com/signup?request_type=builderId). Use your email or an existing login. Complete email verification and enter your contact details directly on AWS. Keep passwords, verification codes and any requested payment details private. See the [AWS signup guide](https://docs.aws.amazon.com/accounts/latest/reference/sign-in-new.html).
2. Confirm that the console shows **Free plan** and available credits. If AWS offers only a paid plan or asks you to upgrade, stop before creating resources. The [AWS Free Tier FAQ](https://aws.amazon.com/free/free-tier-faqs/) explains eligibility and identity checks.
3. Use the Region assigned to your project. AWS lists [Elastic Beanstalk among the services included in the new Free Tier](https://docs.aws.amazon.com/accounts/latest/reference/supported-services-sign-up-new.html). Confirm that your account allows the selected instance type and storage.
4. Check the remaining credits and expiration date in AWS Settings. Eligible new customers start with USD 100 in credits and may earn up to USD 100 more. The [Free plan ends](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html) when credits run out or six months pass, whichever happens first. Running instances, storage and networking can consume credits. Terminate the environment after the demo.

## 1. Push and download

The prepared branch tracks `origin/codex/lab-13`. From the project folder, push the local commit.

```sh
git push origin codex/lab-13
```

1. Open [GitHub Actions](https://github.com/Syed-Saleh-Programmer/Mental-BurnOut-Prediction-in-Tech-Workers-ML-Project/actions). Select **PHP Docker tests and AWS bundle** for your branch and commit.
2. Wait for the green check. The [workflow](../.github/workflows/docker-php.yml) builds and tests PHP and Nginx, extracts the AWS package, and tests the extracted copy on port 80. The FastAPI and Pages runs are separate.
3. Under **Artifacts**, download **workwell-aws.zip**. Keep it zipped. The workflow uploads the ZIP directly and records its SHA-256 checksum in the run summary. The download is available for 14 days. Only pushes and manual runs publish it.

The ZIP contains the application source, Dockerfiles, dependency locks, synthetic dataset, trusted model and required research files. The [packaging script](../deploy/aws/package.py) places `docker-compose.yml` at the archive root. GitHub does not sign in to AWS or start any billable services. AWS builds the images from this source when you deploy.

## 2. Create the AWS environment

Use the [Elastic Beanstalk console](https://console.aws.amazon.com/elasticbeanstalk/) in your project's Region. The [AWS Docker Compose quickstart](https://docs.aws.amazon.com/elasticbeanstalk/latest/dg/docker-compose-quickstart.html) describes this deployment model.

| Console setting | Selection |
| --- | --- |
| Application | Create an application named `workwell` |
| Environment | Standard web server environment, single instance |
| Platform | **Docker running on 64bit Amazon Linux 2023**, recommended platform version |
| Application code | Upload **workwell-aws.zip** and give it a unique version label such as `workwell-<short-commit>` |
| Service access | Select or create an Elastic Beanstalk service role and EC2 instance profile for a web tier using the console prompts |
| Capacity | One x86-64 `t3.small` with 25 GiB of `gp3` root storage, subject to your account's [Free Tier eligibility](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-free-tier-usage.html). Verify both in the console before launch |
| Network | Allow outbound internet access for Docker, Composer, pip and npm. Restrict inbound HTTP on port 80 to trusted source IPs. Keep ports 8000 and 8080 closed |
| Monitoring | Basic health reporting for this demo. The app has its own post-deployment health check |
| Database and environment properties | No external database or API key required |

Review the configuration before choosing **Create environment**. See AWS's [service access instructions](https://docs.aws.amazon.com/elasticbeanstalk/latest/dg/using-features.environments.html) and [security group guidance](https://docs.aws.amazon.com/elasticbeanstalk/latest/dg/using-features.managing.ec2.instances.sg.html). Check every attached security group, including the default group. Adding a narrow rule leaves existing broad rules in effect. For a restricted demo, you can start with the AWS sample application, restrict the environment's inbound rules, then use **Upload and deploy** for Workwell.

The [AWS Compose file](../deploy/aws/docker-compose.yml) publishes only Nginx on host port 80. React and the PHP API share one origin. No Pages URL or `VITE_BACKEND_URL` is needed. The backend can read the [environment file generated by Elastic Beanstalk](https://docs.aws.amazon.com/elasticbeanstalk/latest/dg/create_deploy_docker.container.console.html). Keep local `.env` files out of the ZIP.

## 3. Verify and update

Open the environment **Domain** after deployment finishes. Check these paths on that same domain.

| Path | Expected result |
| --- | --- |
| `/api/health` | `status` is `ready`, `model_loaded` is true and `dataset_rows` is 100000 |
| `/` | Workwell opens and the HR demo loads |
| `/research` | The research examples load and the page survives refresh |
| `/docs` | Interactive API documentation opens |

The [post-deployment hook](../deploy/aws/.platform/hooks/postdeploy/01-verify.sh) checks the Nginx-to-PHP route on the instance. If deployment fails, inspect **Events** and request the instance logs. Check `eb-engine.log` for dependency downloads, available disk space or build failures. If the app is healthy locally but the domain times out, check the port 80 rules and your current source IP.

For updates, push again, download the new successful artifact, then choose **Upload and deploy** on the existing environment. Use **Application versions** to redeploy an earlier working version. Restarts and deployments clear temporary HR workspaces. Keep one instance until workspace storage is shared.

When finished, **terminate the environment** and review stored application versions and S3 artifacts. See the [AWS cleanup steps](https://docs.aws.amazon.com/elasticbeanstalk/latest/dg/docker-compose-quickstart.html) for resources that can remain.
