import os
import glob
import logging
import tldextract
from datetime import datetime

import jpype
import jpype.imports

import asyncio
import concurrent.futures

from src.helper_methods import check_endpoint_type, get_topk_graphs

logging.getLogger().setLevel(logging.INFO)

# point it to the jar file for the void generator
# documentation: https://jpype.readthedocs.io/en/latest/
current_dir = os.getcwd()
debug_mode = False
# commit hash: 62576f81d6a36a1e5da83e4cd560613153032666
jar_path = glob.glob(
    f"{current_dir}/src/void-generator/target/void-generator-*-uber.jar"
)[0]

# Start the JVM with the JAR file
if not jpype.isJVMStarted():
    if debug_mode:
        jpype.startJVM(
            "-Dorg.slf4j.simpleLogger.defaultLogLevel=debug",
            "-Dorg.slf4j.simpleLogger.showDateTime=true",
            "-Dorg.slf4j.simpleLogger.log.org.apache=info",
            classpath=[jar_path],
        )
    else:
        jpype.startJVM(classpath=[jar_path])

# calling the java imports after starting the JVM
from java.lang import System
from picocli import CommandLine
from swiss.sib.swissprot.servicedescription import Generate


async def run_generator(
    test_file_mode: bool = False,
    filepath: str = None,
    repository: str = None,
    select_topk_graphs: bool = False,
    topk: int = 10,
    pick_graphs_from_tail: bool = False,
    endpoint_type_checking: bool = False,
    specific_named_graphs: list[str] = None,
) -> None:
    """
    Generate a VOID file for a given repository (using the Jerwen Bollman VOID generator)
    Reference: https://github.com/JervenBolleman/void-generator

    Args:
        test_file_mode: Whether to use test file mode
        data_name: The name of the data (if test file mode is used)
        repository: The repository URL
        select_topk_graphs: Whether to select the top-k graphs for void generation
        topk: The number of top-k (sub)-graphs to select
        pick_graphs_from_tail: Whether to pick graphs apart from the top-k graphs
        endpoint_type_checking: Whether to check the endpoint type (qlever, virtuoso or sparql)
        specific_named_graphs: A list of specific named graphs to include in the VOID file
    """
    args = []
    cleaned_named_graphs = [
        graph_name.strip()
        for graph_name in (specific_named_graphs or [])
        if graph_name and graph_name.strip()
    ]
    loop = asyncio.get_event_loop()
    void_filename = None
    if test_file_mode:
        if not os.path.exists(filepath):
            raise ValueError(f"The file {filepath} does not exist.")

        filename = filepath.split("/")[-1].split(".")[0]
        void_filename = f"/tmp/void-{filename}.ttl"
        args += [
            f"--from-test-file={filepath}",
            f"--void-file={void_filename}",
            "--iri-of-void=https://example.org/.well-known/void",
            "--repository=https://example.org/sparql",
            "--max-concurrency=200",
        ]
    else:
        if not repository:
            raise ValueError(
                "Repository URL must be provided when not in test file mode"
            )

        # for SPARQL endpoint mode, extract domain from repository URL
        extract_result = tldextract.extract(repository)
        domain_name = extract_result.domain
        logging.info(f"Domain name: {domain_name}")

        datetime_str = str(datetime.now().strftime("%Y-%m-%dT%H-%M-%S"))
        void_filename = f"/tmp/void_{datetime_str}_{domain_name}.ttl"
        args += [
            f"-r={repository}",
            f"-p={repository}",
            f"--void-file={void_filename}",
            f"--iri-of-void=https://rdf.{domain_name}.org/.well-known/void",
            "--max-concurrency=5",
        ]
        logging.info(f"Args: {args}")

        if endpoint_type_checking:
            # endpoint_type = "qlever"
            endpoint_type = check_endpoint_type(repository)
            logging.info(f"Endpoint type: {endpoint_type}")
            args += [
                f"--optimize-for={endpoint_type}",
            ]
        logging.info("End of endpoint type checking")

        if cleaned_named_graphs:
            args += [f"--graphs='{','.join(cleaned_named_graphs)}'"]
        logging.info("End of specific named graphs selection")

        if select_topk_graphs:
            topk_graphs = get_topk_graphs(
                repository, topk, pick_graphs_from_tail=pick_graphs_from_tail
            )

            logging.info(f"Top-k graphs selected for void generation: {topk_graphs}")
            args += [f"--graphs='{','.join(topk_graphs)}'"]
        logging.info("End of top-k graphs selection")

    # http://journal.thobe.org/2013/02/jvms-and-kill-signals.html (Java exit code signals)
    start_time = datetime.now()
    logging.info(
        "Void file generation started at %s with selected_topk_graphs: %s and %s",
        start_time,
        select_topk_graphs,
        cleaned_named_graphs,
    )
    with concurrent.futures.ThreadPoolExecutor() as pool:
        exit_code = await loop.run_in_executor(
            pool, lambda: CommandLine(Generate()).execute(args)
        )
    if exit_code == 0:
        logging.info(
            f"Void file generated successfully, took time: {datetime.now() - start_time}"
        )
        # System.exit(exit_code) # terminate the JVM and the main process, kills docker container
        return void_filename

    msg = f"Void file generation failed with exit code {exit_code}"
    logging.error(msg)
    raise Exception(msg)


if __name__ == "__main__":
    # result = asyncio.run(run_generator(test_file_mode=True, filepath=f"{current_dir}/test/artifacts/data/tutorial.trig"))
    # result = asyncio.run(run_generator(test_file_mode=False, repository="https://data.gesis.org/gesiskg/sparql")) # 00:12:56
    result = asyncio.run(
        run_generator(
            test_file_mode=False,
            repository="https://bso.swissartresearch.net/sparql",
            select_topk_graphs=True,
            topk=20,
        )
    )
    logging.info(f"result: {result}")
