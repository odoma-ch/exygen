import os
import rdflib
from datetime import datetime


def extract_uri_components(
    uri_list: list[tuple[str, rdflib.term.URIRef]],
) -> list[dict]:
    """
    Extract and count URI components from a list of URIs.

    Args:
        uri_list: List of tuples where the first element is the namespace key
                  and the second element is a URI reference

    Returns:
        List of dictionaries, each containing:
        - namespace_key: The namespace prefix (e.g., 'gesis', 'schema')
        - base_url: The base URL prefix from the URI
        - count: How many times this combination appears
    """
    components = {}
    for namespace_key, uri in uri_list:
        if isinstance(namespace_key, str):
            ns_key = (
                namespace_key.split(":")[0] if ":" in namespace_key else namespace_key
            )
        else:
            ns_key = str(namespace_key)

        uri_str = str(uri)[:-1] if str(uri).endswith("#") else str(uri)

        last_slash_idx = uri_str.rfind("/")
        if last_slash_idx > 0:
            base_url = uri_str[: last_slash_idx + 1]
            combo_key = (ns_key, base_url)
            components[combo_key] = components.get(combo_key, 0) + 1

    result = [
        {"namespace_key": ns_key, "base_url": base_url, "count": count}
        for (ns_key, base_url), count in components.items()
    ]
    result.sort(key=lambda x: x["count"], reverse=True)
    return result


def dict_to_shex_str(
    cp_dict: dict,
    namespaces_list: list,
    with_prefixes: bool = True,
    save_shex_to_file: bool = False,
) -> str:
    """
    Convert a dictionary of class and property information to a SHEX string

    Args:
        cp_dict: Dictionary of class and property information
        namespaces_list: List of namespaces
        with_prefixes: Whether to include prefixes in the SHEX string
        save_shex_to_file: Whether to save the SHEX string to a file

    Returns:
        SHEX string
    """
    shex_strings = []
    # add base main namespace prefixes to the shex file
    namespaces_str = "\n".join(
        [f"PREFIX {_[0]}: <{_[1]}>" for _ in namespaces_list if not ":" in _[0]]
    )
    namespaces_with_colon = extract_uri_components(
        [_ for _ in namespaces_list if ":" in _[0]]
    )
    namespaces_str += "\n"
    namespaces_str += "\n".join(
        [
            f"PREFIX {_['namespace_key']}: <{_['base_url']}>"
            for _ in namespaces_with_colon
            if not (_["namespace_key"] in namespaces_str)
        ]
    )

    for class_name in cp_dict:
        # using * to indicate that the property is optional (zero or more, more flexibility)
        properties_str = " ;\n    ".join(
            [f"{prop} {dtype}*" for prop, dtype in cp_dict[class_name]]
        )
        # zero or more rdf triples with base class and there is one RDF triple with any value (for classes not mentioned by VOID)
        class_str = f"""        
{class_name} {{
    a [ {class_name} ]* ;
    a . + ;
    {properties_str} 
}}
        """
        shex_strings.append(class_str)

    final_answer = (
        f"{namespaces_str}\n\n{''.join(shex_strings)}"
        if with_prefixes
        else f"{''.join(shex_strings)}"
    )

    # for local debugging
    if save_shex_to_file:
        current_dir = os.getcwd()
        datetime_str = str(datetime.now().strftime("%Y-%m-%dT%H-%M-%S"))
        with open(
            f"{current_dir}/test/artifacts/shex/shex_result_{datetime_str}.txt", "w"
        ) as f:
            f.write(final_answer)

    return final_answer
