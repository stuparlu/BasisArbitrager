/* The running image (backend BASystemController): the app info the shell shows. */
import {ApiRouteLiterals} from '../../common/literals/routes/ApiRouteLiterals.js';
import { transport } from '../transport/index.js';

const R = ApiRouteLiterals;

export const info = () => transport.get(R.INFO);
