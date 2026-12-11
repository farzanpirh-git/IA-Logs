# Third-party components for the v0.1.0 source candidate

The source package contains build recipes and dependency declarations. Docker
images, downloaded model weights, dependency caches, provider binaries and
upstream chart archives are distribution artifacts with their own terms.

| Component | Version or revision | License information |
| --- | --- | --- |
| [LogSynth](https://pypi.org/project/logsynth/0.3.1/) | 0.3.1 | MIT. `Infrastructure/simulator/templates/nginx-error.yaml` adapts diagnostic examples from the pinned package's `logsynth/presets/nginx-error.yaml`. The complete [LogSynth MIT license and copyright notice](LICENSES/LogSynth-MIT.txt) accompanies the adapted template. |
| [LogAn](https://raw.githubusercontent.com/Log-Analyzer/LogAn/70d49757b3994050521cc6a4045c14ceee869848/LICENSE) | `70d49757b3994050521cc6a4045c14ceee869848` | Apache-2.0. The Dockerfile copies the upstream license to `/opt/app/LOGAN-LICENSE`. |
| [Drain3-rs](https://github.com/Log-Analyzer/Drain3-rs/tree/70e76b8a8a87663092a55b41d1a185bcb4d12f88) | `70e76b8a8a87663092a55b41d1a185bcb4d12f88`, wheel 0.9.11 | The pinned project and wheel metadata declare MIT. The wheel contains no license file. Obtain the applicable copyright and permission notice before image redistribution. |
| [Fluent Bit](https://github.com/fluent/fluent-bit/blob/v5.2.1/LICENSE) and [Fluent Helm chart](https://github.com/fluent/helm-charts/blob/fluent-bit-0.59.0/LICENSE) | 5.2.1 and chart 0.59.0 | Apache-2.0. The upstream chart is downloaded during installation. Local values are project configuration. |
| [Kev Q4 ONNX](https://huggingface.co/onnx-community/kev-0.6b-ONNX/tree/5a827091b3d58fe4fdfc02a5a5b2ce364047d678) | `5a827091b3d58fe4fdfc02a5a5b2ce364047d678` | Pinned model card declares Apache-2.0. Local Compose downloads the weights to its model cache. |
| [NLI MiniLM2](https://huggingface.co/cross-encoder/nli-MiniLM2-L6-H768/tree/b95119ce93d3e065de6214e38cd4a97b0f2f2c6d) | `b95119ce93d3e065de6214e38cd4a97b0f2f2c6d` | Pinned model card declares Apache-2.0. Review the upstream notices and base-model chain before distributing a LogAn image. |
| [Unsloth Gemma 3 1B IT GGUF](https://huggingface.co/unsloth/gemma-3-1b-it-GGUF/tree/f0b45be0aac41bd6a100a4b5734cad5f67255bfb) | `f0b45be0aac41bd6a100a4b5734cad5f67255bfb` | [Gemma Terms of Use](https://gemma.ai/resources/terms/) apply, including distribution conditions. The optional image embeds the GGUF and uses a rolling llama.cpp base image tag. |
| Next.js and React | 16.5.0 and 19.3.1 | MIT in `package-lock.json`. The lock also records native image dependencies under LGPL/MPL and other licenses. Inventory actual runtime files and preserve their license and notice material before distributing an image. |
| Python dependencies and Terraform providers/modules | See `backend/requirements.txt`, `Infrastructure/logan-lambda/requirements.txt`, Terraform root module versions and `.terraform.lock.hcl` | The test LogAn image resolves PyTorch 2.6.0+cpu (BSD) and patool 1.15.0 (GPL in wheel metadata). The patool wheel includes no license file. Confirm its exact terms and corresponding source obligations before distributing that image. Inventory resolved dependencies, native libraries and notices for each distributed platform. |

## Release assets

The email header uses the IA-Logs wordmark as text. The Apache, HAProxy, MongoDB, MySQL, PostgreSQL and Redis demo templates use original synthetic scenarios. The Nginx template retains its upstream attribution and MIT license.

The root Apache-2.0 license covers approved project-owned source code. Each upstream component retains its existing terms.
