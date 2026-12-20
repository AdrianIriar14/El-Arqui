const TAMANO_MAXIMO_MB = 10;
const FORMATOS_PERMITIDOS = ['image/jpeg', 'image/png', 'image/webp'];

const fileInput = document.getElementById('fileInput');
const dropZone = document.getElementById('dropZone');
const vistaPrevia = document.getElementById('vistaPrevia');
const textoDropZone = document.getElementById('textoDropZone');
const boton = document.getElementById('btnAnalizar');
const estado = document.getElementById('estado');
const detalle = document.getElementById('detalle');
const detalleCuerpo = document.getElementById('detalleCuerpo');

const TEXTO_INICIAL = textoDropZone.textContent;

let imagen = null;
let analizando = false;

const numero = (valor) => valor.toLocaleString('es-BO', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const bolivianos = (valor) => 'Bs. ' + numero(valor);

function mostrarEstado(texto, tipo) {
    estado.textContent = 'Estado: ' + texto;
    estado.className = 'arqui-status' + (tipo ? ' ' + tipo : '');
}

function limpiarResultado() {
    document.getElementById('materiales').textContent = 'Bs. --,--';
    document.getElementById('manoObra').textContent = 'Bs. --,--';
    document.getElementById('acabados').textContent = 'Bs. --,--';
    document.getElementById('total').textContent = 'Bs. --,--';
    document.getElementById('area').textContent = '-- m²';
    document.getElementById('tiempo').textContent = '-- Semanas';
    detalleCuerpo.replaceChildren();
    detalle.hidden = true;
}

function bloquear(activo) {
    analizando = activo;
    boton.disabled = activo;
    fileInput.disabled = activo;
    dropZone.classList.toggle('bloqueada', activo);
    boton.textContent = activo ? 'Analizando...' : '¡Analizar Presupuesto!';
}

function quitarImagen() {
    limpiarResultado();
    imagen = null;
    fileInput.value = '';
    if (vistaPrevia.src) URL.revokeObjectURL(vistaPrevia.src);
    vistaPrevia.removeAttribute('src');
    vistaPrevia.hidden = true;
    textoDropZone.textContent = TEXTO_INICIAL;
}

function seleccionarImagen(archivo) {
    if (!archivo || analizando) return;
    if (!FORMATOS_PERMITIDOS.includes(archivo.type)) {
        quitarImagen();
        mostrarEstado('Formato no soportado. Usa una imagen JPG, PNG o WEBP.', 'error');
        return;
    }
    if (archivo.size > TAMANO_MAXIMO_MB * 1024 * 1024) {
        quitarImagen();
        mostrarEstado(`La imagen supera el máximo de ${TAMANO_MAXIMO_MB} MB.`, 'error');
        return;
    }
    limpiarResultado();
    imagen = archivo;
    if (vistaPrevia.src) URL.revokeObjectURL(vistaPrevia.src);
    vistaPrevia.src = URL.createObjectURL(archivo);
    vistaPrevia.hidden = false;
    textoDropZone.textContent = 'Haz clic o arrastra otra imagen para cambiarla';
    mostrarEstado('Imagen seleccionada: ' + archivo.name + ' ✅');
}

function mostrarResultado(datos) {
    document.getElementById('materiales').textContent = bolivianos(datos.materiales);
    document.getElementById('manoObra').textContent = bolivianos(datos.mano_obra);
    document.getElementById('acabados').textContent = bolivianos(datos.acabados);
    document.getElementById('total').textContent = bolivianos(datos.total);
    document.getElementById('area').textContent = numero(datos.area_m2) + ' m²';
    document.getElementById('tiempo').textContent = datos.tiempo + (datos.tiempo === 1 ? ' Semana' : ' Semanas');

    detalleCuerpo.replaceChildren();
    let categoriaActual = null;
    for (const item of datos.detalle) {
        if (item.categoria !== categoriaActual) {
            categoriaActual = item.categoria;
            const fila = detalleCuerpo.insertRow();
            fila.className = 'fila-categoria';
            const celda = fila.insertCell();
            celda.colSpan = 4;
            celda.textContent = categoriaActual;
        }
        const fila = detalleCuerpo.insertRow();
        fila.insertCell().textContent = item.nombre;
        fila.insertCell().textContent = numero(item.cantidad) + ' ' + item.unidad;
        fila.insertCell().textContent = bolivianos(item.precio_unitario);
        fila.insertCell().textContent = bolivianos(item.subtotal);
    }
    detalle.hidden = false;
}

async function analizar() {
    if (!imagen) {
        mostrarEstado('Primero selecciona una imagen.', 'error');
        return;
    }

    bloquear(true);
    limpiarResultado();
    mostrarEstado('Analizando plano con IA... ⏳');

    const formData = new FormData();
    formData.append('file', imagen);

    try {
        const respuesta = await fetch('/analizar', { method: 'POST', body: formData });
        const datos = await respuesta.json().catch(() => null);
        if (!respuesta.ok || !datos) {
            throw new Error((datos && datos.error) || 'El servidor respondió con un error inesperado.');
        }
        mostrarResultado(datos);
        mostrarEstado('¡Análisis completado!', 'exito');
    } catch (error) {
        console.error(error);
        const mensaje = error instanceof TypeError ? 'No se pudo conectar con el servidor.' : error.message;
        mostrarEstado(mensaje, 'error');
    } finally {
        bloquear(false);
    }
}

fileInput.addEventListener('change', () => seleccionarImagen(fileInput.files[0]));
boton.addEventListener('click', analizar);

['dragenter', 'dragover'].forEach((evento) => dropZone.addEventListener(evento, (e) => {
    e.preventDefault();
    if (!analizando) dropZone.classList.add('arrastrando');
}));
['dragleave', 'drop'].forEach((evento) => dropZone.addEventListener(evento, (e) => {
    e.preventDefault();
    dropZone.classList.remove('arrastrando');
}));
dropZone.addEventListener('drop', (e) => seleccionarImagen(e.dataTransfer.files[0]));
