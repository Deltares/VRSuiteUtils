# VRSuiteUtils #

This repository contains preprocessing tools to process input from a WBI assessment and openly available data to generate input databases for the [VRTOOL](https://github.com/Deltares/Veiligheidsrendement). Additionally it contains tools to process and analyze results from the VRTOOL. Further guidelines can be found [here](https://deltares-research.github.io/VrtoolDocumentation/).

The current version that this repository pertains to is VRTOOL v1.2.0

The subfolder [vrlite](vrlite/README.md) contains VRTOOL-Lite, a standalone package (documentation in Dutch) to explore the failure probability of a dike trajectory when strengthening or sparing individual sections, without costs.

## How do I get set up? ##
Installation instructions are found [here](https://deltares-research.github.io/VrtoolDocumentation/Installaties/index.html) for general users. 

Of course it is also possible to download the repository and run it from the environment as specified in the .yml and .toml files.
Use of [Pixi](https://pixi.sh/latest/) is advised for this. Then run:

```
pixi install -e dev
```

## Contribution and usage ##
VRSuiteUtils is shared with the MIT license. 

If you want to contribute contact the repository owner. Any contribution should be testable and useful for more than just your own case study, otherwise you should keep it locally or generalize first. Contributions can be shared using a Pull Request that will be reviewed by the repository owners.

## Who do I talk to? ##

For questions about the repository contact Wouter Jan Klerk or Stephan Rikkert.

wouterjan.klerk@deltares.nl

stephan.rikkert@deltares.nl
